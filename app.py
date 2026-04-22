"""
VisionAssist — Backend Server
Flask + Flask-SocketIO server with MJPEG video streaming and real-time detection events.
"""
import cv2
import threading
import time
import os
from flask import Flask, render_template, Response, jsonify, request
from flask_socketio import SocketIO
from model_loader import VisionModel
from audio_engine import AudioEngine

# ──────────────────────────────────────────────────────────────────
# App setup
# ──────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.config["SECRET_KEY"] = "visionassist-secret-2024"
socketio = SocketIO(app, cors_allowed_origins="*", async_mode="threading")

# ──────────────────────────────────────────────────────────────────
# Shared state
# ──────────────────────────────────────────────────────────────────
frame_lock = threading.Lock()
latest_frame = None          # always the newest annotated frame

is_running = False
camera_thread = None

model = VisionModel()
audio_engine = AudioEngine()

config = {
    "model_size": "s",
    "confidence": 0.45,
    "cooldown": 2.0,
    "max_objects": 3,
}

# ──────────────────────────────────────────────────────────────────
# Camera + detection thread
# ──────────────────────────────────────────────────────────────────
def camera_loop():
    global latest_frame, is_running
    try:
        print("[Camera] Initializing...")
        cap = cv2.VideoCapture(0)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_FPS, 30)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        if not cap.isOpened():
            print("[Camera] ERROR: Could not open webcam")
            socketio.emit("error", {"message": "Cannot access webcam"})
            is_running = False
            return

        print("[Camera] Ready")
        socketio.emit("status", {"message": "Camera ready", "type": "success"})

        last_detect_time = 0
        last_annotated = None
        first_frame = True

        while is_running:
            ret, frame = cap.read()
            if not ret:
                print("[Camera] Failed to read frame")
                time.sleep(0.05)
                continue

            if first_frame:
                print("[Camera] First frame received")
                first_frame = False

            now = time.time()

            # Run YOLO detection at ~10 Hz (every 100 ms)
            if now - last_detect_time >= 0.1:
                last_detect_time = now
                detections, annotated = model.detect(
                    frame,
                    conf=config["confidence"],
                    max_objects=config["max_objects"],
                )
                last_annotated = annotated

                if detections:
                    messages = audio_engine.process_detections(
                        detections, config["cooldown"]
                    )
                    stats = audio_engine.get_stats()
                    socketio.emit(
                        "detections",
                        {
                            "objects": detections,
                            "messages": messages,
                            "stats": stats,
                        },
                    )
                else:
                    clear_msg = audio_engine.get_clear_message()
                    socketio.emit(
                        "detections",
                        {
                            "objects": [],
                            "messages": (
                                [{"text": clear_msg, "priority": 9}] if clear_msg else []
                            ),
                            "stats": audio_engine.get_stats(),
                        },
                    )

            # Store the newest annotated frame for MJPEG streaming
            display = last_annotated if last_annotated is not None else frame
            with frame_lock:
                latest_frame = display.copy()

        cap.release()
        print("[Camera] Stopped")
        socketio.emit("status", {"message": "Camera stopped", "type": "info"})
    except Exception as e:
        print(f"[Camera] CRITICAL ERROR: {e}")
        is_running = False



# ──────────────────────────────────────────────────────────────────
# MJPEG streaming generator
# ──────────────────────────────────────────────────────────────────
def generate_mjpeg():
    while True:
        with frame_lock:
            frame = latest_frame

        if frame is None:
            time.sleep(0.033)
            continue

        ret, buffer = cv2.imencode(
            ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80]
        )
        if ret:
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n"
                + buffer.tobytes()
                + b"\r\n"
            )
        time.sleep(0.033)  # cap at ~30 fps


# ──────────────────────────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(
        generate_mjpeg(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/api/start", methods=["POST"])
def start_camera():
    global camera_thread, is_running
    if not is_running:
        is_running = True
        audio_engine.reset()
        camera_thread = threading.Thread(target=camera_loop, daemon=True)
        camera_thread.start()
        return jsonify({"status": "started"})
    return jsonify({"status": "already_running"})


@app.route("/api/stop", methods=["POST"])
def stop_camera():
    global is_running
    is_running = False
    return jsonify({"status": "stopped"})


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    global config
    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        new_size = data.get("model_size")
        if new_size and new_size != config["model_size"]:
            config["model_size"] = new_size
            socketio.emit("status", {"message": f"Loading YOLOv8{new_size}...", "type": "info"})
            threading.Thread(
                target=lambda: model.load_model(new_size), daemon=True
            ).start()
        for key in ("confidence", "cooldown", "max_objects"):
            if key in data:
                config[key] = data[key]
        return jsonify({"status": "ok", "config": config})
    return jsonify(config)


@app.route("/api/stats")
def api_stats():
    return jsonify(audio_engine.get_stats())


@app.route("/api/camera_status")
def camera_status():
    return jsonify({"running": is_running})


# ──────────────────────────────────────────────────────────────────
# SocketIO events
# ──────────────────────────────────────────────────────────────────
@socketio.on("connect")
def on_connect():
    socketio.emit(
        "status",
        {"message": "Connected to VisionAssist server", "type": "success"},
    )
    socketio.emit("config_update", config)


@socketio.on("disconnect")
def on_disconnect():
    print("Client disconnected")


# ──────────────────────────────────────────────────────────────────
# Entry point
# ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("  VisionAssist — AI Vision for Everyone")
    print("=" * 55)
    print(f"  Local:   http://localhost:5000")
    print(f"  Network: http://0.0.0.0:5000")

    # Optional ngrok tunnel for mobile access
    try:
        token = os.environ.get("NGROK_AUTHTOKEN", "")
        if token:
            from pyngrok import ngrok, conf as ngrok_conf
            ngrok_conf.get_default().auth_token = token
            public_url = ngrok.connect(5000)
            print(f"  Mobile:  {public_url}")
            print("  (scan the URL above on your phone)")
        else:
            print("  Mobile:  set NGROK_AUTHTOKEN env var to enable")
    except Exception:
        print("  Mobile:  ngrok unavailable (optional)")

    print("=" * 55)
    socketio.run(app, host="0.0.0.0", port=5000, debug=False,
                 use_reloader=False, allow_unsafe_werkzeug=True)
