"""Small geometry helpers: zones are polygons, stop lines are two points."""

import math

import cv2
import numpy as np


def inside(polygon, x, y):
    pts = np.array(polygon, dtype=np.float32)
    return cv2.pointPolygonTest(pts, (float(x), float(y)), False) >= 0


def side_of_line(line, x, y):
    """Positive on one side of the line, negative on the other, 0 on it.
    The number is the distance in pixels."""
    (x1, y1), (x2, y2) = line
    length = math.hypot(x2 - x1, y2 - y1) or 1.0
    return ((x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)) / length


def distance_to_line(line, x, y):
    return abs(side_of_line(line, x, y))


def position_along(line, x, y):
    """0 at the first end of the line, 1 at the second end, outside 0..1 beyond the ends."""
    (x1, y1), (x2, y2) = line
    dx, dy = x2 - x1, y2 - y1
    length_sq = dx * dx + dy * dy or 1.0
    return ((x - x1) * dx + (y - y1) * dy) / length_sq


def centroid(polygon):
    pts = np.array(polygon, dtype=np.float32)
    return float(pts[:, 0].mean()), float(pts[:, 1].mean())


def crop(frame, roi):
    """roi is [x, y, w, h] or None for the whole frame."""
    if not roi:
        return frame
    x, y, w, h = [int(v) for v in roi]
    return frame[y:y + h, x:x + w]


def roi_offset(roi):
    if not roi:
        return 0, 0
    return int(roi[0]), int(roi[1])
