"""
VisionAssist — Model Loader
Wraps YOLOv8 inference with structured detection output,
direction/distance estimation, and visual annotation.
"""
import cv2
import numpy as np
from ultralytics import YOLO

# ──────────────────────────────────────────────────────────────────
# Priority: lower number = more important (spoken first)
# ──────────────────────────────────────────────────────────────────
PRIORITY_MAP = {
    "person": 1,
    "car": 2, "truck": 2, "bus": 2, "motorcycle": 2, "bicycle": 2,
    "dog": 3, "cat": 3, "horse": 3, "cow": 3,
    "chair": 4, "couch": 4, "bed": 4, "dining table": 4,
    "door": 4, "stairs": 4, "toilet": 4, "sink": 4,
    "bottle": 5, "cup": 5, "bowl": 5, "knife": 5, "fork": 5,
    "laptop": 5, "keyboard": 5, "mouse": 5, "cell phone": 5,
    "backpack": 5, "handbag": 5, "umbrella": 5,
    "book": 6, "clock": 6, "vase": 6, "remote": 6,
}

# BGR colors per priority level
COLOR_MAP = {
    1: (50,  50,  255),   # red   — people
    2: (0,   165, 255),   # orange — vehicles
    3: (255, 0,   255),   # magenta — animals
    4: (0,   255, 255),   # cyan   — furniture / hazards
    5: (0,   255, 100),   # green  — everyday objects
    6: (180, 180, 180),   # grey   — misc
}
DEFAULT_COLOR = (200, 200, 200)

# Friendly renames for TTS
LABEL_RENAMES = {
    "sports ball": "ball",
    "dining table": "table",
    "cell phone": "phone",
    "hot dog": "hotdog",
    "potted plant": "plant",
    "fire hydrant": "hydrant",
    "stop sign": "stop sign",
    "parking meter": "meter",
    "teddy bear": "teddy",
    "wine glass": "glass",
    "baseball bat": "bat",
    "baseball glove": "glove",
    "tennis racket": "racket",
}

# Category groups for colour legend
CATEGORY_LABELS = {
    1: "Person",
    2: "Vehicle",
    3: "Animal",
    4: "Furniture/Hazard",
    5: "Object",
    6: "Misc",
}


class VisionModel:
    def __init__(self):
        self.model_size = "s"
        self.model = None
        self.model_lock = __import__("threading").Lock()
        self.load_model("s")

    # ──────────────────────────────────────────────────────────────
    # Load / switch model
    # ──────────────────────────────────────────────────────────────
    def load_model(self, size: str = "s"):
        size = size.strip().lower()
        if size not in ("n", "s", "m", "l", "x"):
            size = "s"
        path = f"yolov8{size}.pt"
        with self.model_lock:
            self.model = YOLO(path)
            self.model_size = size
        print(f"[Model] Loaded YOLOv8{size}")

    # ──────────────────────────────────────────────────────────────
    # Inference
    # ──────────────────────────────────────────────────────────────
    def detect(self, frame: np.ndarray, conf: float = 0.45, max_objects: int = 5):
        """
        Run inference on a single BGR frame.
        Returns:
            detections  – list of dicts (sorted by priority)
            annotated   – BGR frame with bounding boxes drawn
        """
        h, w = frame.shape[:2]
        zone_w = w // 3          # left / centre / right thirds
        annotated = frame.copy()

        with self.model_lock:
            if self.model is None:
                return [], annotated
            results = self.model(frame, verbose=False, conf=conf)

        detections = []

        for r in results:
            for box in r.boxes:
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                cls   = int(box.cls[0].item())
                label = self.model.names[cls]
                confidence = float(box.conf[0].item())

                # Friendly name
                display_label = LABEL_RENAMES.get(label, label)

                # ── Direction ──────────────────────────────────────
                cx = (x1 + x2) // 2
                if cx < zone_w:
                    direction = "on your left"
                    dir_short = "LEFT"
                elif cx > 2 * zone_w:
                    direction = "on your right"
                    dir_short = "RIGHT"
                else:
                    direction = "ahead"
                    dir_short = "AHEAD"

                # ── Distance (by bounding-box height ratio) ────────
                box_h = y2 - y1
                ratio  = box_h / h
                if ratio > 0.65:
                    distance      = "very close"
                    dist_level    = 3
                elif ratio > 0.35:
                    distance      = "nearby"
                    dist_level    = 2
                elif ratio > 0.15:
                    distance      = "in the distance"
                    dist_level    = 1
                else:
                    distance      = "far away"
                    dist_level    = 0

                priority = PRIORITY_MAP.get(label, 6)
                color    = COLOR_MAP.get(priority, DEFAULT_COLOR)

                detections.append(
                    {
                        "label":      display_label,
                        "raw_label":  label,
                        "confidence": round(confidence, 2),
                        "direction":  direction,
                        "dir_short":  dir_short,
                        "distance":   distance,
                        "dist_level": dist_level,
                        "priority":   priority,
                        "category":   CATEGORY_LABELS.get(priority, "Object"),
                        "bbox":       [int(x1), int(y1), int(x2), int(y2)],
                        "color_hex":  "#{:02x}{:02x}{:02x}".format(
                            color[2], color[1], color[0]
                        ),
                    }
                )

                # ── Draw bounding box ──────────────────────────────
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

                text = f"{display_label} {confidence:.0%}"
                (tw, th), _ = cv2.getTextSize(
                    text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
                )
                # Label background pill
                cv2.rectangle(
                    annotated,
                    (x1, y1 - th - 12),
                    (x1 + tw + 10, y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (x1 + 5, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 0, 0),
                    2,
                )

                # Direction badge (bottom-right of box)
                badge_text = dir_short
                (bw, bh), _ = cv2.getTextSize(
                    badge_text, cv2.FONT_HERSHEY_SIMPLEX, 0.45, 1
                )
                cv2.rectangle(
                    annotated,
                    (x2 - bw - 10, y2),
                    (x2, y2 + bh + 8),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    badge_text,
                    (x2 - bw - 5, y2 + bh + 3),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    (0, 0, 0),
                    1,
                )

        # Sort by priority, then distance (closest first)
        detections.sort(key=lambda d: (d["priority"], -d["dist_level"]))

        # Overlay model info
        cv2.putText(
            annotated,
            f"YOLOv8{self.model_size}  |  {len(detections)} obj",
            (10, h - 12),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (200, 200, 200),
            1,
        )

        return detections[:max_objects], annotated
