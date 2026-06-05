import socket
import threading
import time
import queue
from database import get_rule_maps, get_room_member_ids, get_user_buzzer_enabled, log_morse_signal, log_morse_decode

# Fixed TCP port. ESP32 connects TO this computer/server on this port.
# Users cannot change this port from the website.
ESP32_PORT = 9000
LETTER_GAP_SECONDS = 1.5

lock = threading.Lock()

# discovered ESP32 devices: ip -> {sock, addr, assigned_user_id, connected_at, lastEvent}
devices = {}

# user_id -> selected ESP32 ip
connections = {}

# user_id -> decode context
contexts = {}

# user_id -> state visible by web
states = {}

_server_started = False

# SSE subscribers: owner/user id -> set of queues.
# Browser pages listen to these queues so LED/button state updates immediately,
# instead of waiting for HTTP polling.
_subscribers = {}

# Optional Flask-SocketIO object. WebSocket is faster than polling/SSE for tiny LED events.
_socketio = None

def set_socketio(socketio):
    global _socketio
    _socketio = socketio



def _snapshot_state_locked(user_id):
    st = states.setdefault(int(user_id), _default_state()).copy()
    return st


def _publish_state(user_id):
    """Push latest device state to browser clients.

    Fast path: Flask-SocketIO WebSocket room device_<user_id>.
    Fallback path: SSE queue, kept for browsers that cannot use Socket.IO.
    """
    user_id = int(user_id)
    with lock:
        st = _snapshot_state_locked(user_id)
        targets = list(_subscribers.get(user_id, set()))

    # WebSocket push: this is the fastest browser update path for LED/button events.
    if _socketio is not None:
        try:
            _socketio.emit("device_state", st, room=f"device_{user_id}")
        except Exception:
            pass

    # SSE fallback. Keep only the newest states for slow browsers.
    for q in targets:
        try:
            while q.qsize() > 2:
                try:
                    q.get_nowait()
                except Exception:
                    break
            q.put_nowait(st)
        except Exception:
            pass


def subscribe_device_state(user_id):
    """Return a Queue that receives device state updates for one user/owner."""
    user_id = int(user_id)
    q = queue.Queue(maxsize=10)
    with lock:
        _subscribers.setdefault(user_id, set()).add(q)
        q.put(_snapshot_state_locked(user_id))
    return q


def unsubscribe_device_state(user_id, q):
    user_id = int(user_id)
    with lock:
        subs = _subscribers.get(user_id)
        if subs and q in subs:
            subs.remove(q)
        if subs is not None and not subs:
            _subscribers.pop(user_id, None)



def _default_state():
    return {
        "connected": False,
        "ip": "",
        "currentInput": "",
        "decodedText": "",
        "lastLetter": "",
        "lastEvent": "",
        "red": False,
        "green": False,
        "blue": False,
        "error": "",
    }


def _refresh_light_state(st):
    now = time.time()
    if st.get("red_until") and now >= st["red_until"]:
        st["red"] = False
        st["red_until"] = None
    if st.get("green_until") and now >= st["green_until"]:
        st["green"] = False
        st["green_until"] = None
    # Website does not show blue, but keep the field for compatibility.
    st["blue"] = bool(st.get("connected"))
    st["blue_until"] = None


def get_device_state(user_id):
    user_id = int(user_id)
    with lock:
        st = states.setdefault(user_id, _default_state())
        # If selected device disappeared, mark user disconnected.
        selected_ip = connections.get(user_id)
        if selected_ip and selected_ip not in devices:
            connections.pop(user_id, None)
            st["connected"] = False
            st["ip"] = ""
            st["lastEvent"] = "DISCONNECTED"
            st["red"] = False
            st["green"] = False
        _refresh_light_state(st)
        return st.copy()


def _set_lights_off(st):
    st["red"] = False
    st["green"] = False
    st["red_until"] = None
    st["green_until"] = None


def _send_to_ip(ip, command):
    """Send a command directly to a discovered ESP32 by IP."""
    with lock:
        sock = devices.get(ip, {}).get("sock")
    if not sock:
        return False
    try:
        sock.sendall((command.rstrip("\n") + "\n").encode())
        return True
    except Exception:
        return False


def start_tcp_server(host="0.0.0.0", port=ESP32_PORT):
    """Start the TCP server that ESP32 devices connect to.

    This replaces the old design where Flask connected to each ESP32.
    Now ESP32 connects to the computer, so the computer can automatically know
    which ESP32 IPs are online and show them in the website dropdown.
    """
    global _server_started
    with lock:
        if _server_started:
            return
        _server_started = True
    threading.Thread(target=_tcp_accept_loop, args=(host, port), daemon=True).start()


def _tcp_accept_loop(host, port):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, int(port)))
    srv.listen(20)
    print(f"ESP32 TCP server listening on {host}:{port}")
    while True:
        sock, addr = srv.accept()
        ip = addr[0]
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with lock:
            # If the same ESP32 reconnects, close the old socket and replace it.
            old = devices.get(ip, {}).get("sock")
            if old and old is not sock:
                try:
                    old.close()
                except Exception:
                    pass
            devices[ip] = {
                "sock": sock,
                "addr": addr,
                "assigned_user_id": None,
                "connected_at": time.time(),
                "lastEvent": "ESP32 ONLINE",
            }
        try:
            sock.sendall(b"CONNECTED_TO_CHAT_SERVER\n")
        except Exception:
            pass
        threading.Thread(target=_device_reader_loop, args=(ip, sock), daemon=True).start()


def _device_reader_loop(ip, sock):
    buf = ""
    try:
        while True:
            data = sock.recv(1024)
            if not data:
                break
            buf += data.decode(errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                _handle_line_from_ip(ip, line.strip())
    except Exception:
        pass
    finally:
        _remove_device(ip, sock)


def _remove_device(ip, sock):
    affected_users = []
    with lock:
        current = devices.get(ip)
        if current and current.get("sock") is sock:
            devices.pop(ip, None)
        for uid, selected_ip in list(connections.items()):
            if selected_ip == ip:
                affected_users.append(uid)
                connections.pop(uid, None)
                st = states.setdefault(uid, _default_state())
                st["connected"] = False
                st["ip"] = ""
                st["lastEvent"] = "ESP32 OFFLINE"
                _set_lights_off(st)
    try:
        sock.close()
    except Exception:
        pass
    for uid in affected_users:
        _publish_state(uid)


def _assigned_user_for_ip(ip):
    dev = devices.get(ip)
    if not dev:
        return None
    uid = dev.get("assigned_user_id")
    return int(uid) if uid else None


def _handle_line_from_ip(ip, line):
    if not line:
        return
    with lock:
        if ip in devices:
            devices[ip]["lastEvent"] = line
        user_id = _assigned_user_for_ip(ip)
    # If no user selected this ESP32 yet, keep it discovered but do not decode.
    if not user_id:
        return
    _handle_line(user_id, line)


def get_connected_ip_map():
    """Return {ip: user_id_or_None} for ESP32 devices currently connected to TCP server."""
    with lock:
        return {ip: dev.get("assigned_user_id") for ip, dev in devices.items()}


def is_ip_used_by_other(user_id, ip):
    user_id = int(user_id)
    ip = (ip or "").strip()
    with lock:
        dev = devices.get(ip)
        if not dev:
            return False
        used_by = dev.get("assigned_user_id")
        return used_by is not None and int(used_by) != user_id


def get_esp32_ip_options(user_id):
    """Build IP dropdown from ESP32 devices that are actually connected.

    Because ESP32 now connects to this TCP server, no manual IP list is needed.
    If an IP is assigned to another user, the website marks it as
    'Other user is using' and disables it.
    """
    user_id = int(user_id)
    with lock:
        options = []
        for ip in sorted(devices.keys()):
            used_by = devices[ip].get("assigned_user_id")
            options.append({
                "ip": ip,
                "used": used_by is not None,
                "used_by_me": used_by is not None and int(used_by) == user_id,
                "used_by_other": used_by is not None and int(used_by) != user_id,
            })
        return options


def connect_esp32(user_id, ip, port=ESP32_PORT):
    """Assign an already-connected ESP32 device to this user.

    This does not open an outgoing socket anymore. The ESP32 must connect to
    this computer first, then its IP appears in the dropdown.
    """
    user_id = int(user_id)
    ip = (ip or "").strip()
    if not ip:
        raise ValueError("Please select an ESP32 IP.")
    with lock:
        dev = devices.get(ip)
        if not dev:
            raise ValueError("This ESP32 is not connected to the TCP server yet.")
        used_by = dev.get("assigned_user_id")
        if used_by is not None and int(used_by) != user_id:
            raise ValueError("Other user is using this ESP32 IP.")
        # Release this user's old device, but keep the ESP32 socket online.
        old_ip = connections.get(user_id)
        old_sock = None
        if old_ip and old_ip in devices and old_ip != ip:
            devices[old_ip]["assigned_user_id"] = None
            old_sock = devices[old_ip].get("sock")
        connections[user_id] = ip
        dev["assigned_user_id"] = user_id
        st = states.setdefault(user_id, _default_state())
        st.update({"connected": True, "ip": ip, "error": "", "lastEvent": "SELECTED", "blue": True})
    if old_sock:
        try:
            old_sock.sendall(b"UNSELECTED\n")
        except Exception:
            pass
    send_to_esp32(user_id, "SELECTED")
    _publish_state(user_id)
    return True


def disconnect_esp32(user_id):
    """Disconnect this user from their ESP32 and close the ESP32 socket.

    Closing the socket makes the physical ESP32 blue LED turn OFF. The ESP32
    sketch will reconnect automatically, and then it will appear in the IP list
    again as unused.
    """
    user_id = int(user_id)
    sock = None
    with lock:
        ip = connections.pop(user_id, None)
        if ip and ip in devices:
            devices[ip]["assigned_user_id"] = None
            sock = devices[ip].get("sock")
        st = states.setdefault(user_id, _default_state())
        st["connected"] = False
        st["ip"] = ""
        st["lastEvent"] = "DISCONNECTED"
        st["blue"] = False
        _set_lights_off(st)
    if sock:
        try:
            sock.sendall(b"UNSELECTED\n")
            time.sleep(0.05)
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass
    _publish_state(user_id)



def transfer_owner(old_user_id, new_user_id):
    """Move ESP32 ownership and Morse state from guest/login session to real user.

    Used after a successful login. The ESP32 can be selected before login, so
    the temporary negative owner id must become the real database user id.
    """
    old_user_id = int(old_user_id)
    new_user_id = int(new_user_id)
    if old_user_id == new_user_id:
        return
    with lock:
        # If the real user already had another device, release it first.
        old_real_ip = connections.pop(new_user_id, None)
        old_real_sock = None
        if old_real_ip and old_real_ip in devices:
            devices[old_real_ip]["assigned_user_id"] = None
            old_real_sock = devices[old_real_ip].get("sock")

        ip = connections.pop(old_user_id, None)
        if ip:
            connections[new_user_id] = ip
            if ip in devices:
                devices[ip]["assigned_user_id"] = new_user_id

        if old_user_id in states:
            states[new_user_id] = states.pop(old_user_id)
        else:
            states.setdefault(new_user_id, _default_state())
        if old_user_id in contexts:
            contexts[new_user_id] = contexts.pop(old_user_id)
        states[new_user_id]["connected"] = bool(ip)
        states[new_user_id]["ip"] = ip or ""
        states[new_user_id]["lastEvent"] = "LOGIN TRANSFER"

    if old_real_sock:
        try:
            old_real_sock.sendall(b"UNSELECTED\n")
        except Exception:
            pass
    if ip:
        send_to_esp32(new_user_id, "SELECTED")
    _publish_state(new_user_id)


def set_context(user_id, room_id, method_id, page="unknown"):
    user_id = int(user_id)
    with lock:
        contexts[user_id] = {
            "room_id": int(room_id) if room_id else None,
            "method_id": int(method_id),
            "page": page,
            "pending": states.setdefault(user_id, _default_state()).get("currentInput", ""),
            "decoded": states.setdefault(user_id, _default_state()).get("decodedText", ""),
            "last_signal_at": contexts.get(user_id, {}).get("last_signal_at"),
        }


def clear_decoded_text(user_id):
    user_id = int(user_id)
    with lock:
        st = states.setdefault(user_id, _default_state())
        st["decodedText"] = ""
        st["currentInput"] = ""
        st["lastLetter"] = ""
        if user_id in contexts:
            contexts[user_id]["decoded"] = ""
            contexts[user_id]["pending"] = ""
            contexts[user_id]["last_signal_at"] = None
    _publish_state(user_id)


def consume_decoded_text(user_id):
    text = get_device_state(user_id).get("decodedText", "")
    clear_decoded_text(user_id)
    return text


def append_space_to_decoded(user_id):
    user_id = int(user_id)
    with lock:
        ctx = contexts.setdefault(user_id, {"room_id": None, "method_id": 1, "pending": "", "decoded": "", "last_signal_at": None})
        st = states.setdefault(user_id, _default_state())
        if ctx.get("decoded") and not ctx["decoded"].endswith(" "):
            ctx["decoded"] += " "
        ctx["pending"] = ""
        ctx["last_signal_at"] = None
        st["currentInput"] = ""
        st["decodedText"] = ctx.get("decoded", "")
        st["lastEvent"] = "SPACE"
        _set_lights_off(st)
    _publish_state(user_id)


def backspace_decoded(user_id):
    user_id = int(user_id)
    with lock:
        ctx = contexts.setdefault(user_id, {"room_id": None, "method_id": 1, "pending": "", "decoded": "", "last_signal_at": None})
        st = states.setdefault(user_id, _default_state())
        if ctx.get("pending"):
            ctx["pending"] = ctx["pending"][:-1]
            st["currentInput"] = ctx["pending"]
            st["lastEvent"] = "BACKSPACE SIGNAL"
        else:
            ctx["decoded"] = ctx.get("decoded", "")[:-1]
            st["decodedText"] = ctx.get("decoded", "")
            st["lastLetter"] = ""
            st["lastEvent"] = "BACKSPACE TEXT"
        _set_lights_off(st)
    _publish_state(user_id)

def _handle_line(user_id, line):
    if not line:
        return
    if line in ("INPUT|.", "DOT"):
        try:
            log_morse_signal(
                user_id=int(user_id),
                esp32_ip=connections.get(int(user_id)),
                morse_signal="."
            )
        except Exception as e:
            print("log DOT error:", e)

        _add_signal(user_id, ".")

    elif line in ("INPUT|-", "DASH"):
        try:
            log_morse_signal(
                user_id=int(user_id),
                esp32_ip=connections.get(int(user_id)),
                morse_signal="-"
            )
        except Exception as e:
            print("log DASH error:", e)

        _add_signal(user_id, "-")

    elif line == "BUTTON|DOWN":
        with lock:
            st = states.setdefault(user_id, _default_state())
            st["lastEvent"] = "BUTTON DOWN"
            st["green"] = True
            st["red"] = False
            st["green_until"] = None
            st["red_until"] = None
    elif line == "BUTTON|DOT":
        with lock:
            st = states.setdefault(user_id, _default_state())
            st["lastEvent"] = "HOLD DOT"
            st["green"] = True
            st["red"] = False
            st["green_until"] = None
            st["red_until"] = None
    elif line == "BUTTON|DASH":
        with lock:
            st = states.setdefault(user_id, _default_state())
            st["lastEvent"] = "HOLD DASH"
            st["green"] = False
            st["red"] = True
            st["green_until"] = None
            st["red_until"] = None
    elif line == "BUTTON|UP":
        with lock:
            st = states.setdefault(user_id, _default_state())
            st["lastEvent"] = "BUTTON UP"
            st["green"] = False
            st["red"] = False
            st["green_until"] = None
            st["red_until"] = None
    elif line.startswith("LED|"):
        parts = line.split("|")
        if len(parts) >= 4:
            with lock:
                st = states.setdefault(user_id, _default_state())
                st["green"] = parts[1] == "1"
                st["red"] = parts[2] == "1"
                st["lastEvent"] = line
                st["green_until"] = None
                st["red_until"] = None
    else:
        with lock:
            states.setdefault(user_id, _default_state())["lastEvent"] = line
    _publish_state(user_id)


def _add_signal(user_id, signal):
    now = time.time()
    user_id = int(user_id)
    with lock:
        ctx = contexts.setdefault(user_id, {"room_id": None, "method_id": 1, "pending": "", "decoded": "", "last_signal_at": None})
        ctx["pending"] += signal
        ctx["last_signal_at"] = now
        st = states.setdefault(user_id, _default_state())
        st["currentInput"] = ctx["pending"]
        st["lastEvent"] = "DOT" if signal == "." else "DASH"
        # Do NOT change green/red here.
        # LED state should follow the ESP32 LED / BUTTON messages directly.
        # Changing lights on INPUT caused the browser to miss short green pulses.
    _publish_state(user_id)


def send_to_esp32(user_id, command):
    user_id = int(user_id)
    with lock:
        ip = connections.get(user_id)
        sock = devices.get(ip, {}).get("sock") if ip else None
    if not sock:
        return False
    try:
        sock.sendall((command.rstrip("\n") + "\n").encode())
        return True
    except Exception:
        disconnect_esp32(user_id)
        return False


def add_signal(user_id, signal):
    """Append a dot or dash signal for a user — same as a physical ESP32 button press.

    Used by the click-input feature when ALLOW_CLICK_INPUT is True.
    """
    if signal not in (".", "-"):
        raise ValueError("signal must be '.' or '-'")
    _add_signal(int(user_id), signal)


def buzz_esp32(user_id):
    return send_to_esp32(user_id, "BUZZ")


def notify_room_message(room_id, sender_id):
    """Buzz users who received a message in a room they are not currently viewing."""
    try:
        members = get_room_member_ids(room_id)
    except Exception:
        return
    for member_id in members:
        member_id = int(member_id)
        if member_id == int(sender_id):
            continue
        try:
            if not get_user_buzzer_enabled(member_id):
                continue
        except Exception:
            continue
        with lock:
            ctx = contexts.get(member_id, {})
            active_room = ctx.get("room_id")
            connected = states.setdefault(member_id, _default_state()).get("connected")
        if connected and active_room != int(room_id):
            buzz_esp32(member_id)
            with lock:
                st = states.setdefault(member_id, _default_state())
                st["lastEvent"] = f"BUZZ ROOM {room_id}"


def letter_timeout_worker():
    while True:
        time.sleep(0.1)
        now = time.time()
        jobs = []
        with lock:
            for user_id, ctx in list(contexts.items()):
                if ctx.get("pending") and ctx.get("last_signal_at") and now - ctx["last_signal_at"] >= LETTER_GAP_SECONDS:
                    code = ctx["pending"]
                    method_id = ctx.get("method_id", 1)
                    ctx["pending"] = ""
                    ctx["last_signal_at"] = None
                    jobs.append((user_id, method_id, code))
        for user_id, method_id, code in jobs:
            _finalize_code(user_id, method_id, code)


def _finalize_code(user_id, method_id, code):
    try:
        _, encoded_to_plain = get_rule_maps(method_id)
        letter = encoded_to_plain.get(code, "?")
    except Exception as e:
        letter = "?"
        with lock:
            states.setdefault(user_id, _default_state())["error"] = str(e)
    with lock:
        ctx = contexts.setdefault(user_id, {"room_id": None, "method_id": method_id, "pending": "", "decoded": "", "last_signal_at": None})
        
        if letter != "?":
            ctx["decoded"] += letter
        st = states.setdefault(user_id, _default_state())
        st["currentInput"] = ""
        st["lastLetter"] = letter
        st["decodedText"] = ctx.get("decoded", "")
        st["lastEvent"] = f"DECODED {code} = {letter}"
        # Keep LED controlled by ESP32 LED/BUTTON events only.
        st["blue"] = bool(st.get("connected"))
        esp32_ip = connections.get(user_id)

    try:
        log_morse_decode(
            user_id=user_id,
            esp32_ip=esp32_ip,
            page=ctx["page"],
            method_id=method_id,
            morse_code=code,
            dot_count=code.count("."),
            dash_count=code.count("-"),
            success= letter != "?",
            decoded_char=letter if letter != "?" else None,
        )

    except Exception as e:

        print("log decode error:", e)
    _publish_state(user_id)

