# MorseFace Chat

ESP32 Morse-code chat app with web login/register, optional face recognition, unread room counts, buzzer notification, and MySQL records.

## New in this package

- Uses `face_recognition` 128D face embeddings when available.
- Falls back to OpenCV LBP if `face_recognition` is not installed.
- Includes `database.sql` for manually creating/upgrading the MySQL schema.
- Keeps `users.face_hash` as `LONGTEXT`, so multi-sample face data fits.
- Login/Register username and password are filled by ESP32 Morse input.
- Register face setup uses camera capture only; upload image option is removed.

## Install

```bash
python -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -r requirements.txt
```

You already tested this successfully if this works:

```bash
python -c "import face_recognition; print('face_recognition ok')"
```

## Database

The app auto-creates and upgrades tables when `python main.py` runs.

Manual setup option:

```bash
mysql -u root -p < database.sql
```

Default config is in `database.py`:

```python
DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "Embedded-System",
}
```

## Run

```bash
python main.py
```

Open:

```text
http://127.0.0.1:5555
```

For camera on private IP, use HTTPS or browser insecure-origin dev settings. Camera APIs often work on `localhost` but may fail on `http://192.168.x.x` or `http://172.20.x.x`.

## ESP32

Upload:

```text
final-tcp-chat.ino
```

Change this line to your computer's private IP:

```cpp
const char* TCP_SERVER_IP_TEXT = "172.20.10.3";
```

The ESP32 connects to TCP server port `9000`. The web page discovers connected ESP32 IPs automatically.

## Face recognition behavior

Register:

1. Open Camera
2. Capture / Re-capture
3. The browser captures multiple face samples
4. Server stores 128D face embeddings in `users.face_hash`

Login:

1. Open Camera
2. Scan Face
3. Browser sends multiple frames
4. Server compares against all `face_enabled` users
5. If matched, username is filled
6. Password is still required through ESP32 Morse

## LED sync note
This version follows the older working LED sync approach more closely:
- ESP32 is the source of truth for Green/Red LED states.
- ESP32 sends LED/BUTTON status immediately when the button changes.
- Flask does not turn Green/Red off when INPUT arrives; it only records Morse input.
- Browser refreshes device LED/input state every 30ms for a more synchronized feel.

If Green/Red still feels delayed, confirm Serial Monitor shows `LED|...` or `BUTTON|...` lines immediately when pressing the ESP32 button.

## Fast LED/WebSocket version

This version improves LED sync using a faster path:

```text
ESP32 LED|green|red|blue event
→ TCP server receives it immediately
→ Flask-SocketIO emits device_state through WebSocket
→ Browser updates Green/Red LED immediately
```

Important changes:

- ESP32 uses `WiFi.setSleep(false)`.
- ESP32 uses `client.setNoDelay(true)` after TCP connection.
- ESP32 sends `LED|1|0|1` style state messages whenever physical LED state changes.
- Flask emits `device_state` with Socket.IO rooms: `device_<owner_id>`.
- Browser uses Socket.IO first; SSE remains as fallback.

Install extra dependency:

```bash
pip install -r requirements.txt
```

Run:

```bash
python main.py
```

Re-upload `final-tcp-chat.ino` to ESP32.
