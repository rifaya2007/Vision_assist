"""
VisionAssist — Audio Engine
Smart announcement queue with per-object cooldowns,
priority ordering, and session statistics.
"""
import time
from collections import defaultdict


# Objects that should always trigger a warning prefix
WARNING_LABELS = {"car", "truck", "bus", "motorcycle", "knife"}

# Objects that are dangerous at close range
CLOSE_WARNING = {"person", "car", "truck", "bus", "motorcycle", "bicycle"}


class AudioEngine:
    def __init__(self):
        self.reset()

    def reset(self):
        """Reset all state (called when camera restarts)."""
        self._last_spoken: dict[str, float] = {}   # key -> timestamp
        self._last_clear_time: float = 0.0
        self._session_stats: dict[str, int] = defaultdict(int)
        self._log: list[dict] = []                 # last N announcements

    # ──────────────────────────────────────────────────────────────
    # Process a list of detections → return messages to speak
    # ──────────────────────────────────────────────────────────────
    def process_detections(
        self, detections: list, cooldown: float = 2.0
    ) -> list[dict]:
        """
        Given a sorted detection list (priority, distance),
        return a list of {text, priority} dicts that are due to be spoken.
        """
        now = time.time()
        messages = []

        for det in detections:
            label     = det["label"]
            direction = det["direction"]
            distance  = det["distance"]
            dist_lvl  = det.get("dist_level", 1)
            priority  = det["priority"]

            # Use a compound key so same object at different positions
            # is treated independently
            key = f"{label}|{det['dir_short']}"

            # Halve the cooldown for very close high-priority objects
            effective_cooldown = cooldown
            if dist_lvl == 3 and priority <= 2:
                effective_cooldown = max(0.8, cooldown * 0.4)

            if now - self._last_spoken.get(key, 0) >= effective_cooldown:
                text = self._build_message(label, direction, distance, priority)
                messages.append({"text": text, "priority": priority})
                self._last_spoken[key] = now
                self._session_stats[label] += 1
                self._log.append({"time": now, "text": text, "priority": priority})

                # Keep log bounded
                if len(self._log) > 200:
                    self._log = self._log[-200:]

        return messages

    # ──────────────────────────────────────────────────────────────
    # "Path clear" announcement (throttled)
    # ──────────────────────────────────────────────────────────────
    def get_clear_message(self) -> str | None:
        now = time.time()
        if now - self._last_clear_time >= 5.0:
            self._last_clear_time = now
            return "Path is clear"
        return None

    # ──────────────────────────────────────────────────────────────
    # Build natural-language announcement
    # ──────────────────────────────────────────────────────────────
    def _build_message(
        self, label: str, direction: str, distance: str, priority: int
    ) -> str:
        label_cap = label.capitalize()

        if priority == 1:        # Person
            return f"{label_cap} {distance} {direction}"

        elif priority == 2:      # Vehicle
            if label in WARNING_LABELS:
                return f"Warning! {label_cap} {distance} {direction}"
            return f"{label_cap} {distance} {direction}"

        elif priority == 3:      # Animal
            return f"{label_cap} {distance} {direction}"

        elif priority == 4:      # Furniture / hazard
            return f"{label_cap} {distance} {direction}"

        else:                    # Generic object
            return f"{label_cap} {direction}"

    # ──────────────────────────────────────────────────────────────
    # Session statistics
    # ──────────────────────────────────────────────────────────────
    def get_stats(self) -> dict:
        recent_log = self._log[-30:]
        return {
            "total_announcements": len(self._log),
            "session_counts": dict(self._session_stats),
            "top_objects": sorted(
                self._session_stats.items(), key=lambda x: -x[1]
            )[:5],
            "recent_log": [
                {
                    "text": e["text"],
                    "priority": e["priority"],
                    "time": round(e["time"], 1),
                }
                for e in recent_log
            ],
        }
