import cv2
import time
from ultralytics import YOLO
import win32com.client

# 1. Init Windows SAPI - no freezing issues
speaker = win32com.client.Dispatch("SAPI.SpVoice")
speaker.Rate = 2 # -10 to 10, 2 = slightly fast
speaker.Volume = 100 # 0 to 100

def speak(text):
    print(f"TTS: {text}")
    speaker.Speak(text) # SAPI handles queueing, non-blocking

# 2. Load YOLO model
speak("Loading model")
model = YOLO('yolov8n.pt') # use 'yolov8s.pt' for better accuracy

# 3. Open webcam
cap = cv2.VideoCapture(0)
cap.set(3, 1280)
cap.set(4, 720)

if not cap.isOpened():
    print("Error: Cannot access camera")
    exit()

frame_width = int(cap.get(3))
frame_center = frame_width // 2
last_spoken = ""
last_time = 0
speak_delay = 2.0

speak("Vision assist system ready. Press Q to quit")

while True:
    ret, frame = cap.read()
    if not ret:
        speak("Camera disconnected")
        break

    results = model(frame, verbose=False, conf=0.5)

    found_object = False
    for r in results:
        for box in r.boxes:
            found_object = True
            x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)

            cls = int(box.cls[0].item())
            label = model.names[cls]
            conf = float(box.conf[0].item())

            # Rename for natural speech
            if label == "sports ball":
                label = "ball"

            # Direction
            obj_center = (x1 + x2) // 2
            if obj_center < frame_center - 150:
                direction = "on left"
            elif obj_center > frame_center + 150:
                direction = "on right"
            else:
                direction = "ahead"

            # Distance
            box_height = y2 - y1
            if box_height > frame.shape[0] * 0.6:
                distance = "very close"
            elif box_height > frame.shape[0] * 0.3:
                distance = "close"
            else:
                distance = ""

            message = f"{label} {distance} {direction}".strip()
            message = ' '.join(message.split())

            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.putText(frame, f"{label} {conf:.2f}", (x1, y1-10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            # This will speak every time now
            if message!= last_spoken or time.time() - last_time > speak_delay:
                speak(message)
                last_spoken = message
                last_time = time.time()
            break

    if not found_object and time.time() - last_time > 4:
        speak("Path clear")
        last_time = time.time()

    cv2.imshow('Vision Assist - Press Q to quit', frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

speak("System stopping")
cap.release()
cv2.destroyAllWindows()