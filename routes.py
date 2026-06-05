from functools import wraps
import json
import queue
import time
import uuid
from flask import request, redirect, jsonify, render_template, session, url_for, Response, stream_with_context
from mysql.connector import IntegrityError

try:
    from flask_socketio import join_room, leave_room
except Exception:
    join_room = None
    leave_room = None


from database import (
    DEFAULT_RULES,
    create_direct_room,
    create_group_room,
    create_method_with_rules,
    create_user,
    decode_text,
    get_face_enabled_users,
    delete_method,
    get_messages,
    get_method_rules,
    get_methods,
    get_user,
    get_user_rooms,
    get_users_except,
    is_room_member,
    mark_room_read,
    save_message,
    update_buzzer_enabled,
    update_password,
    verify_user,
    update_user_face
)
from tcp import connect_esp32, disconnect_esp32, consume_decoded_text, get_device_state, set_context, clear_decoded_text, append_space_to_decoded, backspace_decoded, notify_room_message, get_esp32_ip_options, transfer_owner, subscribe_device_state, unsubscribe_device_state, add_signal
from face_utils import (
    process_face_input,
    process_face_samples,
    process_face_probe_list,
    find_best_face_match,
    get_face_engine_name,
)

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def current_user():
    return get_user(session["user_id"])


def get_auth_owner_id():
    """Temporary owner id for ESP32/Morse input before login.

    Login/Register pages do not have a real user_id yet, but they still need
    Morse decoding. We use a negative session id so it never conflicts with
    real MySQL user ids.
    """
    if "auth_owner_id" not in session:
        session["auth_owner_id"] = -int(uuid.uuid4().int % 1000000000) - 1
    return int(session["auth_owner_id"])


def default_method_id():
    methods = get_methods()
    return int(methods[0]["id"]) if methods else 1


def _device_event_stream(owner_id):
    q = subscribe_device_state(owner_id)

    def generate():
        try:
            while True:
                try:
                    data = q.get(timeout=15)
                    yield "data: " + json.dumps(data) + "\n\n"
                except queue.Empty:
                    # Keep the connection alive through proxies/browsers.
                    yield ": keep-alive\n\n"
        finally:
            unsubscribe_device_state(owner_id, q)

    headers = {
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return Response(stream_with_context(generate()), mimetype="text/event-stream", headers=headers)



def register_socketio_handlers(socketio):
    """Register Socket.IO handlers for fast device/LED streaming.

    Browser subscribes to a device owner id. The server verifies that the id is
    either the current logged-in user id or the temporary auth_owner_id used on
    login/register pages.
    """
    if socketio is None or join_room is None:
        return

    @socketio.on("subscribe_device")
    def handle_subscribe_device(data):
        owner_id = int((data or {}).get("owner_id", 0))
        allowed = False
        if "user_id" in session and owner_id == int(session["user_id"]):
            allowed = True
        if "auth_owner_id" in session and owner_id == int(session["auth_owner_id"]):
            allowed = True
        if not allowed:
            return {"success": False, "message": "Not allowed"}
        join_room(f"device_{owner_id}")
        return {"success": True}

    @socketio.on("unsubscribe_device")
    def handle_unsubscribe_device(data):
        owner_id = int((data or {}).get("owner_id", 0))
        try:
            leave_room(f"device_{owner_id}")
        except Exception:
            pass
        return {"success": True}

def register_routes(app, allow_click_input=False):
    @app.context_processor
    def inject_globals():
        return {"allow_click_input": allow_click_input}

    @app.route("/")
    def home():
        if "user_id" in session:
            return redirect(url_for("chat"))
        return redirect(url_for("login"))

    @app.route("/register", methods=["GET", "POST"])
    def register():
        error = ""
        auth_owner_id = get_auth_owner_id()
        method_id = default_method_id()
        set_context(auth_owner_id, None, method_id, "register")
        if request.method == "POST":
            try:
                username = request.form.get("username", "")
                password = request.form.get("password", "")
                use_face = request.form.get("use_face") == "1"
                face_hash = None
                face_image_path = None
                if use_face:
                    raw_list = request.form.get("face_image_data_list", "")
                    face_samples = []

                    if raw_list:
                        try:
                            face_samples = json.loads(raw_list)
                        except Exception:
                            face_samples = []

                    single_face = request.form.get("face_image_data", "")
                    if single_face and not face_samples:
                        face_samples = [single_face]

                    if not face_samples:
                        raise ValueError("Please capture your face, or turn off face recognition.")

                    face_hash, face_image_path = process_face_samples(
                        face_samples,
                        save_prefix=f"user_{username}_register_face"
                    )

                create_user(username, password, face_hash, face_image_path, use_face)
                clear_decoded_text(auth_owner_id)
                return redirect(url_for("login", message="Register success. Please login."))
            except IntegrityError:
                error = "Username already exists"
            except Exception as e:
                error = str(e)
        return render_template(
            "register.html",
            owner_id=auth_owner_id,
            error=error,
            device=get_device_state(auth_owner_id),
            esp32_ip_options=get_esp32_ip_options(auth_owner_id),
        )

    @app.route("/api/face-identify", methods=["POST"])
    def api_face_identify():
        data = request.get_json(silent=True) or {}
        try:
            # Accept either one captured image or several webcam frames.
            # Several frames are much more stable than one frame, because the
            # camera exposure/focus and face position may change after the first scan.
            images = data.get("face_image_data_list")
            if not images:
                images = [data.get("face_image_data", "")]

            users = get_face_enabled_users()
            if not users:
                return jsonify({"success": False, "message": "No account has face recognition enabled"}), 404

            probes = process_face_probe_list(images)

            if not probes:
                return jsonify({
                    "success": False,
                    "message": "No face detected. Please face the camera directly and scan again.",
                    "engine": get_face_engine_name(),
                }), 400

            best_match, best_distance = find_best_face_match(probes, users)

            if not best_match:
                return jsonify({
                    "success": False,
                    "message": "No matching face found. Try facing the camera directly and scan again.",
                    "distance": best_distance,
                    "engine": get_face_engine_name(),
                }), 404

            return jsonify({
                "success": True,
                "username": best_match["username"],
                "distance": best_distance,
                "model": best_match.get("face_match_model", get_face_engine_name()),
                "score": best_match.get("face_match_score", best_distance),
                "message": "Face matched. Please enter password."
            })
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        auth_owner_id = get_auth_owner_id()
        method_id = default_method_id()
        set_context(auth_owner_id, None, method_id, "login")
        if request.method == "POST":
            user = verify_user(request.form.get("username", ""), request.form.get("password", ""))
            if user:
                transfer_owner(auth_owner_id, user["id"])
                session.pop("auth_owner_id", None)
                session["user_id"] = user["id"]
                session["username"] = user["username"]
                return redirect(url_for("chat"))
            error = "Invalid username or password"
        return render_template(
            "login.html",
            owner_id=auth_owner_id,
            error=error,
            message=request.args.get("message", ""),
            device=get_device_state(auth_owner_id),
            esp32_ip_options=get_esp32_ip_options(auth_owner_id),
        )

    @app.route("/auth-status")
    def auth_status():
        auth_owner_id = get_auth_owner_id()
        set_context(auth_owner_id, None, default_method_id(), "auth")
        data = get_device_state(auth_owner_id)
        data["ip_options"] = get_esp32_ip_options(auth_owner_id)
        return jsonify(data)

    @app.route("/auth-device-stream")
    def auth_device_stream():
        auth_owner_id = get_auth_owner_id()
        set_context(auth_owner_id, None, default_method_id(), "auth")
        return _device_event_stream(auth_owner_id)

    @app.route("/api/auth-connect-esp32", methods=["POST"])
    def api_auth_connect_device():
        auth_owner_id = get_auth_owner_id()
        data = request.get_json(silent=True) or {}
        ip = (data.get("esp32_ip") or "").strip()
        if not ip:
            return jsonify({"success": False, "message": "Please select an ESP32 IP"}), 400
        try:
            connect_esp32(auth_owner_id, ip)
            set_context(auth_owner_id, None, default_method_id(), "auth")
            return jsonify({
                "success": True,
                "device": get_device_state(auth_owner_id),
                "ip_options": get_esp32_ip_options(auth_owner_id),
            })
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/api/auth-disconnect-esp32", methods=["POST"])
    def api_auth_disconnect_device():
        auth_owner_id = get_auth_owner_id()
        disconnect_esp32(auth_owner_id)
        clear_decoded_text(auth_owner_id)
        return jsonify({
            "success": True,
            "device": get_device_state(auth_owner_id),
            "ip_options": get_esp32_ip_options(auth_owner_id),
        })

    @app.route("/api/auth-esp32-action", methods=["POST"])
    def api_auth_esp32_action():
        auth_owner_id = get_auth_owner_id()
        data = request.get_json(silent=True) or {}
        action = data.get("action")
        if action == "space":
            append_space_to_decoded(auth_owner_id)
        elif action == "backspace":
            backspace_decoded(auth_owner_id)
        elif action == "clear":
            clear_decoded_text(auth_owner_id)
        else:
            return jsonify({"success": False, "message": "Unknown action"}), 400
        return jsonify({"success": True, "device": get_device_state(auth_owner_id)})

    @app.route("/logout")
    def logout():
        # Logout should also disconnect this user's ESP32 device connection.
        # The TCP device connection is stored outside the browser session,
        # so we must close it before clearing the session.
        user_id = session.get("user_id")
        if user_id:
            disconnect_esp32(user_id)
            clear_decoded_text(user_id)
        session.clear()
        return redirect(url_for("login", message="Logged out and ESP32 disconnected."))

    @app.route("/chat")
    @login_required
    def chat():
        user_id = session["user_id"]
        rooms = get_user_rooms(user_id)
        methods = get_methods()
        users = get_users_except(user_id)
        room_id = request.args.get("room_id") or (rooms[0]["id"] if rooms else None)
        method_id = request.args.get("method_id") or (methods[0]["id"] if methods else 1)

        messages = []
        if room_id and is_room_member(room_id, user_id):
            messages = get_messages(room_id)
            mark_room_read(room_id, user_id)
            rooms = get_user_rooms(user_id)
        else:
            room_id = None

        # IMPORTANT:
        # Morse decoding must not depend on whether the user has selected
        # or created a chat room. The ESP32 input belongs to the user,
        # not to a room. So we always set the decode context with the
        # current method, even when room_id is None.
        set_context(user_id, room_id, method_id, "chat")

        return render_template(
            "chat.html",
            owner_id=session["user_id"],
            user=current_user(), rooms=rooms, room_id=str(room_id) if room_id else "",
            methods=methods, method_id=str(method_id), users=users, messages=messages,
            device=get_device_state(user_id), rules=get_method_rules(method_id),
            esp32_ip_options=get_esp32_ip_options(user_id),
        )

    @app.route("/connect-esp32", methods=["POST"])
    @login_required
    def connect_device():
        ip = request.form.get("esp32_ip", "").strip()
        try:
            connect_esp32(session["user_id"], ip)
        except Exception as e:
            return redirect(url_for("chat", error=f"ESP32 connect failed: {e}"))
        return redirect(url_for("chat"))



    @app.route("/api/connect-esp32", methods=["POST"])
    @login_required
    def api_connect_device():
        data = request.get_json(silent=True) or {}
        ip = (data.get("esp32_ip") or "").strip()
        if not ip:
            return jsonify({"success": False, "message": "Please select an ESP32 IP"}), 400
        try:
            connect_esp32(session["user_id"], ip)
            return jsonify({"success": True, "device": get_device_state(session["user_id"]), "ip_options": get_esp32_ip_options(session["user_id"])})
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/api/disconnect-esp32", methods=["POST"])
    @login_required
    def api_disconnect_device():
        user_id = session["user_id"]
        disconnect_esp32(user_id)
        clear_decoded_text(user_id)
        return jsonify({
            "success": True,
            "device": get_device_state(user_id),
            "ip_options": get_esp32_ip_options(user_id),
        })

    @app.route("/api/esp32-action", methods=["POST"])
    @login_required
    def api_esp32_action():
        data = request.get_json(silent=True) or {}
        action = data.get("action")

        if action == "space":
            append_space_to_decoded(session["user_id"])
        elif action == "backspace":
            backspace_decoded(session["user_id"])
        elif action == "clear":
            clear_decoded_text(session["user_id"])
        else:
            return jsonify({"success": False, "message": "Unknown action"}), 400

        return jsonify({
            "success": True,
            "device": get_device_state(session["user_id"]),
        })

    @app.route("/api/send-esp32-message", methods=["POST"])
    @login_required
    def api_send_esp32_message():
        data = request.get_json(silent=True) or {}
        room_id = data.get("room_id")
        method_id = data.get("method_id")

        if not room_id or not is_room_member(room_id, session["user_id"]):
            return jsonify({"success": False, "message": "Room not allowed"}), 403

        plain_text = consume_decoded_text(session["user_id"]).strip()
        if not plain_text:
            return jsonify({"success": False, "message": "No ESP32 text yet"}), 400

        try:
            save_message(int(room_id), session["user_id"], int(method_id), plain_text)
            mark_room_read(int(room_id), session["user_id"])
            notify_room_message(int(room_id), session["user_id"])
            return jsonify({
                "success": True,
                "device": get_device_state(session["user_id"]),
                "messages": get_messages(int(room_id)),
            })
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/create-group", methods=["GET", "POST"])
    @login_required
    def create_group():
        user_id = session["user_id"]

        if request.method == "GET":
            methods = get_methods()
            method_id = request.args.get("method_id") or (methods[0]["id"] if methods else 1)

            # Create Group page also needs Morse decoding before any room exists.
            # Without this, ESP32 input would stay pending because the decoder
            # worker only processes users that have a context.
            set_context(user_id, None, method_id, "create_group")

            return render_template(
                "create_group.html",
                owner_id=session["user_id"],
                user=current_user(),
                users=get_users_except(user_id),
                device=get_device_state(user_id),
                rules=get_method_rules(method_id),
                method_id=str(method_id),
                esp32_ip_options=get_esp32_ip_options(user_id),
            )

        # Group name can only come from the ESP32/Morse decoded text.
        # There is no visible text input on the web page.
        name = request.form.get("name", "").strip()
        member_ids = request.form.getlist("member_ids")
        if not name:
            return "Group name required. Please enter it using ESP32 Morse input first.", 400
        room_id = create_group_room(name, user_id, member_ids)
        clear_decoded_text(user_id)
        return redirect(url_for("chat", room_id=room_id, method_id=request.form.get("method_id", "")))

    @app.route("/create-direct", methods=["POST"])
    @login_required
    def create_direct():
        other_id = request.form.get("other_user_id")
        if not other_id:
            return "Please choose a user", 400
        room_id = create_direct_room(session["user_id"], int(other_id))
        return redirect(url_for("chat", room_id=room_id))

    @app.route("/send-message", methods=["POST"])
    @login_required
    def send_message():
        room_id = request.form.get("room_id")
        method_id = request.form.get("method_id")
        plain_text = request.form.get("plain_text", "").strip()
        use_esp32 = request.form.get("use_esp32") == "1"
        if use_esp32:
            plain_text = consume_decoded_text(session["user_id"])
        if not room_id or not is_room_member(room_id, session["user_id"]):
            return "Room not allowed", 403
        if not plain_text:
            return redirect(url_for("chat", room_id=room_id, method_id=method_id))
        try:
            save_message(int(room_id), session["user_id"], int(method_id), plain_text)
            mark_room_read(int(room_id), session["user_id"])
            notify_room_message(int(room_id), session["user_id"])
        except Exception as e:
            return f"Send failed: {e}", 400
        return redirect(url_for("chat", room_id=room_id, method_id=method_id))

    @app.route("/clear-esp32-text", methods=["POST"])
    @login_required
    def clear_esp32_text():
        clear_decoded_text(session["user_id"])
        return redirect(url_for("chat", room_id=request.form.get("room_id", ""), method_id=request.form.get("method_id", "")))

    @app.route("/esp32-space", methods=["POST"])
    @login_required
    def esp32_space():
        append_space_to_decoded(session["user_id"])
        return redirect(url_for("chat", room_id=request.form.get("room_id", ""), method_id=request.form.get("method_id", "")))

    @app.route("/esp32-backspace", methods=["POST"])
    @login_required
    def esp32_backspace():
        backspace_decoded(session["user_id"])
        return redirect(url_for("chat", room_id=request.form.get("room_id", ""), method_id=request.form.get("method_id", "")))

    @app.route("/status")
    @login_required
    def status():
        data = get_device_state(session["user_id"])
        data["ip_options"] = get_esp32_ip_options(session["user_id"])
        return jsonify(data)

    @app.route("/device-stream")
    @login_required
    def device_stream():
        return _device_event_stream(session["user_id"])

    @app.route("/messages/<int:room_id>")
    @login_required
    def messages_api(room_id):
        if not is_room_member(room_id, session["user_id"]):
            return jsonify([])
        mark_room_read(room_id, session["user_id"])
        return jsonify(get_messages(room_id))

    @app.route("/api/rooms")
    @login_required
    def rooms_api():
        return jsonify(get_user_rooms(session["user_id"]))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        user_id = session["user_id"]

        methods = get_methods()
        method_id = (
            request.args.get("method_id")
            or request.form.get("method_id")
            or (methods[0]["id"] if methods else 1)
        )

        set_context(user_id, None, method_id, "profile")

        error = ""
        message = request.args.get("message", "")

        if request.method == "POST":
            action = request.form.get("action", "")
            morse_text = get_device_state(user_id).get("decodedText", "").strip()

            try:
                if action == "password":
                    if not morse_text:
                        raise ValueError("Please enter the new password by ESP32 Morse first.")

                    update_password(user_id, morse_text)
                    clear_decoded_text(user_id)
                    message = "Password updated."

                elif action == "buzzer_on":
                    update_buzzer_enabled(user_id, True)
                    message = "Buzzer enabled."

                elif action == "buzzer_off":
                    update_buzzer_enabled(user_id, False)
                    message = "Buzzer disabled."

                elif action == "update_face":
                    raw_list = request.form.get("face_image_data_list", "")
                    face_samples = []

                    if raw_list:
                        try:
                            face_samples = json.loads(raw_list)
                        except Exception:
                            face_samples = []

                    single_face = request.form.get("face_image_data", "")
                    if single_face and not face_samples:
                        face_samples = [single_face]

                    if not face_samples:
                        raise ValueError("Please capture your new face image first.")

                    face_hash, face_image_path = process_face_samples(
                        face_samples,
                        save_prefix=f"user_{user_id}_profile_face"
                    )

                    update_user_face(user_id, face_hash, face_image_path)
                    message = "Face image updated successfully."

                else:
                    raise ValueError("Unknown profile action.")

            except Exception as e:
                error = str(e)

        return render_template(
            "profile.html",
            owner_id=user_id,
            user=current_user(),
            methods=methods,
            method_id=str(method_id),
            device=get_device_state(user_id),
            rules=get_method_rules(method_id),
            esp32_ip_options=get_esp32_ip_options(user_id),
            error=error,
            message=message,
        )

    @app.route("/new-method", methods=["GET", "POST"])
    @login_required
    def new_method():
        user_id = session["user_id"]
        methods = get_methods()
        method_id = request.args.get("method_id") or (methods[0]["id"] if methods else 1)
        set_context(user_id, None, method_id, "new_method")
        error = ""
        if request.method == "POST":
            try:
                create_method_with_rules(
                    request.form.get("name", ""),
                    request.form.get("description", ""),
                    request.form.get("rules", ""),
                )
                return redirect(url_for("chat"))
            except Exception as e:
                error = str(e)
        return render_template(
            "new_method.html",
            owner_id=user_id,
            error=error,
            name=request.form.get("name", ""),
            description=request.form.get("description", ""),
            rules=request.form.get("rules", DEFAULT_RULES),
            device=get_device_state(user_id),
            esp32_ip_options=get_esp32_ip_options(user_id),
            method_id=str(method_id),
        )

    @app.route("/api/click-signal", methods=["POST"])
    @login_required
    def api_click_signal():
        """Inject a dot or dash as if the ESP32 button was pressed (click-input mode)."""
        if not allow_click_input:
            return jsonify({"success": False, "message": "Click input is disabled"}), 403
        data = request.get_json(silent=True) or {}
        signal = data.get("signal", "")
        try:
            add_signal(session["user_id"], signal)
            return jsonify({"success": True, "device": get_device_state(session["user_id"])})
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/api/auth-click-signal", methods=["POST"])
    def api_auth_click_signal():
        """Same as above but for login/register pages (no user session yet)."""
        if not allow_click_input:
            return jsonify({"success": False, "message": "Click input is disabled"}), 403
        data = request.get_json(silent=True) or {}
        signal = data.get("signal", "")
        try:
            owner_id = get_auth_owner_id()
            add_signal(owner_id, signal)
            return jsonify({"success": True, "device": get_device_state(owner_id)})
        except Exception as e:
            return jsonify({"success": False, "message": str(e)}), 400

    @app.route("/delete-method", methods=["POST"])
    @login_required
    def delete_method_route():
        delete_method(request.form.get("method_id"))
        return redirect(url_for("chat"))