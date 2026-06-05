import threading
from flask import Flask
from flask_socketio import SocketIO
from database import init_db
from routes import register_routes, register_socketio_handlers
from tcp import letter_timeout_worker, start_tcp_server, set_socketio
from pyngrok import ngrok

# Set to True to allow clicking the Morse reference table to input characters
# (in addition to the physical ESP32 button).
# Set to False to require the physical ESP32 button only.
ALLOW_CLICK_INPUT = False

app = Flask(__name__)
app.secret_key = "change-this-secret-key-for-your-project"
socketio = SocketIO(app, async_mode="threading", cors_allowed_origins="*")
set_socketio(socketio)
register_routes(app, allow_click_input=ALLOW_CLICK_INPUT)
register_socketio_handlers(socketio)

if __name__ == "__main__":
    init_db()
    start_tcp_server()
    threading.Thread(target=letter_timeout_worker, daemon=True).start()
    # print("Open: http://127.0.0.1:5555")
    # socketio.run(app, host="0.0.0.0", port=5555, debug=True, use_reloader=False, allow_unsafe_werkzeug=True)

    # public_url = ngrok.connect(5555, "http")
    # print("Public URL:", public_url)

    socketio.run(
        app,
        host="0.0.0.0",
        port=5555,
        debug=True, 
        use_reloader=False, 
        allow_unsafe_werkzeug=True,
        ssl_context=("cert.pem", "key.pem")
    )


