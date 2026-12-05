"""Finding and tracking cars in a frame.

Two ways to do it, with the same output so the rest of the code doesn't care:
  YoloTracker       - the AI model (YOLO26) plus ByteTrack for IDs
  BackgroundTracker - compares the frame to a photo of the empty board
"""

import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from common.config import CONFIG_DIR, ROOT


@dataclass
class Detection:
    track_id: int
    x1: float
    y1: float
    x2: float
    y2: float
    conf: float = 1.0

    @property
    def cx(self):
        return (self.x1 + self.x2) / 2

    @property
    def cy(self):
        return (self.y1 + self.y2) / 2

    def corners(self):
        return [(self.x1, self.y1), (self.x2, self.y1), (self.x2, self.y2), (self.x1, self.y2)]

    def shifted(self, dx, dy):
        return Detection(self.track_id, self.x1 + dx, self.y1 + dy, self.x2 + dx, self.y2 + dy, self.conf)


def pick_device(wanted="auto"):
    if wanted and wanted != "auto":
        return wanted
    try:
        import torch
        if torch.backends.mps.is_available():
            return "mps"
    except Exception:
        pass
    return "cpu"


class YoloTracker:
    def __init__(self, weights, imgsz=640, conf=0.25, classes=None, device="auto"):
        from ultralytics import YOLO  # imported here so bgsub mode works without it

        path = Path(weights)
        if not path.is_absolute():
            path = ROOT / path
        self.model = YOLO(str(path))
        self.imgsz = imgsz
        self.conf = conf
        self.classes = classes
        self.device = pick_device(device)
        print(f"YOLO loaded from {path.name}, running on {self.device}")

    def update(self, frame):
        results = self.model.track(
            frame,
            persist=True,               # keep the same IDs from frame to frame
            tracker="bytetrack.yaml",
            imgsz=self.imgsz,
            conf=self.conf,
            classes=self.classes,
            device=self.device,
            verbose=False,
        )
        boxes = results[0].boxes
        if boxes is None or len(boxes) == 0 or not boxes.is_track:
            return []
        xyxy = boxes.xyxy.cpu().numpy()
        confs = boxes.conf.cpu().numpy()
        ids = boxes.id.int().cpu().tolist()
        return [
            Detection(int(i), float(b[0]), float(b[1]), float(b[2]), float(b[3]), float(c))
            for b, c, i in zip(xyxy, confs, ids)
        ]


class SimpleTracker:
    """Gives each blob an ID by matching it to the closest blob from the last frame."""

    def __init__(self, max_match_px=80, max_missing=10):
        self.max_match_px = max_match_px
        self.max_missing = max_missing
        self.tracks = {}   # id -> (cx, cy, missing_frames)
        self.next_id = 1

    def update(self, boxes):
        centres = [((x1 + x2) / 2, (y1 + y2) / 2) for x1, y1, x2, y2 in boxes]
        pairs = []
        for tid, (tx, ty, _) in self.tracks.items():
            for j, (cx, cy) in enumerate(centres):
                d = math.hypot(cx - tx, cy - ty)
                if d <= self.max_match_px:
                    pairs.append((d, tid, j))
        pairs.sort()

        used_tracks, used_boxes, assigned = set(), set(), {}
        for d, tid, j in pairs:
            if tid in used_tracks or j in used_boxes:
                continue
            used_tracks.add(tid)
            used_boxes.add(j)
            assigned[j] = tid

        for j in range(len(boxes)):
            if j not in assigned:
                assigned[j] = self.next_id
                self.next_id += 1

        new_tracks = {}
        for j, tid in assigned.items():
            new_tracks[tid] = (centres[j][0], centres[j][1], 0)
        for tid, (tx, ty, missing) in self.tracks.items():
            if tid not in new_tracks and missing < self.max_missing:
                new_tracks[tid] = (tx, ty, missing + 1)
        self.tracks = new_tracks

        return [Detection(assigned[j], *boxes[j]) for j in range(len(boxes))]


class BackgroundTracker:
    """Anything that looks different from the empty board is a car.

    This only works if the board, camera and lighting don't change after the
    background photo is taken. Press B in the service window to retake it.
    """

    def __init__(self, background_path, roi=None, diff_threshold=40, min_area_px=250,
                 max_area_px=30000, max_match_px=80):
        self.background_path = Path(background_path)
        self.roi = roi
        self.diff_threshold = diff_threshold
        self.min_area_px = min_area_px
        self.max_area_px = max_area_px
        self.tracker = SimpleTracker(max_match_px=max_match_px)
        self.background = None
        if self.background_path.exists():
            self.background = self._crop(cv2.imread(str(self.background_path)))
        else:
            print(f"No background photo yet ({self.background_path.name}). "
                  "Clear the board and press B.")

    def _crop(self, full_frame):
        if not self.roi:
            return full_frame
        x, y, w, h = [int(v) for v in self.roi]
        return full_frame[y:y + h, x:x + w].copy()

    def set_background(self, full_frame):
        """Takes the whole camera frame (not cropped)."""
        cv2.imwrite(str(self.background_path), full_frame)
        self.background = self._crop(full_frame)
        print(f"Saved background photo to {self.background_path}")

    def find_boxes(self, frame):
        if self.background is None or self.background.shape != frame.shape:
            return []
        a = cv2.GaussianBlur(frame, (5, 5), 0)
        b = cv2.GaussianBlur(self.background, (5, 5), 0)
        diff = cv2.absdiff(a, b).max(axis=2)  # biggest change in any colour channel
        _, mask = cv2.threshold(diff, self.diff_threshold, 255, cv2.THRESH_BINARY)
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.dilate(mask, kernel, iterations=2)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        for c in contours:
            area = cv2.contourArea(c)
            if self.min_area_px <= area <= self.max_area_px:
                x, y, w, h = cv2.boundingRect(c)
                boxes.append((float(x), float(y), float(x + w), float(y + h)))
        return boxes

    def update(self, frame):
        return self.tracker.update(self.find_boxes(frame))


def background_path_for(lens):
    return CONFIG_DIR / f"background_{lens}.png"


def make_detector(settings, lens, roi=None):
    det = settings["detector"]
    if det["mode"] == "bgsub":
        bg = settings["bgsub"]
        return BackgroundTracker(
            background_path_for(lens),
            roi=roi,
            diff_threshold=bg["diff_threshold"],
            min_area_px=bg["min_area_px"],
            max_area_px=bg["max_area_px"],
            max_match_px=bg["max_match_px"],
        )
    return YoloTracker(
        det["weights"],
        imgsz=det.get("imgsz", 640),
        conf=det.get("conf", 0.25),
        classes=det.get("classes"),
        device=det.get("device", "auto"),
    )


def draw_detections(img, detections, highlight=None, colour=(255, 160, 0)):
    """highlight is a set of track ids to draw in red."""
    for d in detections:
        c = (0, 0, 255) if highlight and d.track_id in highlight else colour
        cv2.rectangle(img, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), c, 2)
        cv2.putText(img, str(d.track_id), (int(d.x1), int(d.y1) - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 1, cv2.LINE_AA)
