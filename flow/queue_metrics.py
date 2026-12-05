"""Turns tracked cars into queue numbers for each approach.

A car is "queued" if its centre is inside an approach's lane zone and it has
moved less than stopped_speed_cm_s over the last speed_window_s seconds.
"""

import math
import statistics
from collections import defaultdict, deque

from common.geometry import distance_to_line, inside


class QueueMeter:
    def __init__(self, calibration, flow_settings):
        self.approaches = calibration["approaches"]
        self.px_per_cm = float(calibration["px_per_cm"])
        self.stopped_speed = float(flow_settings["stopped_speed_cm_s"])
        self.window = float(flow_settings["speed_window_s"])
        self.history = defaultdict(deque)        # track id -> deque of (t, cx, cy)
        self.stopped_since = {}                  # track id -> time it stopped
        self.recent_counts = {a: deque(maxlen=flow_settings["smooth_reports"]) for a in self.approaches}
        self.recent_lengths = {a: deque(maxlen=flow_settings["smooth_reports"]) for a in self.approaches}
        self.queued_ids = set()

    def speed_cm_s(self, track_id, t):
        """Average speed over the last `window` seconds, or None if we haven't seen it long enough."""
        hist = self.history[track_id]
        if not hist or t - hist[0][0] < self.window * 0.8:
            return None
        # oldest sample that is at least `window` old
        old = hist[0]
        for sample in hist:
            if t - sample[0] >= self.window:
                old = sample
            else:
                break
        _, x, y = hist[-1]
        dt = max(t - old[0], 1e-3)
        return math.hypot(x - old[1], y - old[2]) / self.px_per_cm / dt

    def update(self, t, detections):
        seen = set()
        for d in detections:
            seen.add(d.track_id)
            hist = self.history[d.track_id]
            hist.append((t, d.cx, d.cy))
            while hist and t - hist[0][0] > self.window * 4:
                hist.popleft()

        # forget cars we haven't seen for 2 s
        for tid in list(self.history):
            if tid not in seen and t - self.history[tid][-1][0] > 2.0:
                del self.history[tid]
                self.stopped_since.pop(tid, None)

        counts = {a: 0 for a in self.approaches}
        far_px = {a: 0.0 for a in self.approaches}
        waits = {a: 0.0 for a in self.approaches}
        queued_now = set()

        for d in detections:
            speed = self.speed_cm_s(d.track_id, t)
            stopped = speed is not None and speed < self.stopped_speed
            approach = None
            for a, cfg in self.approaches.items():
                if inside(cfg["zone"], d.cx, d.cy):
                    approach = a
                    break
            if approach is None or not stopped:
                self.stopped_since.pop(d.track_id, None)
                continue

            queued_now.add(d.track_id)
            self.stopped_since.setdefault(d.track_id, t)
            counts[approach] += 1
            waits[approach] = max(waits[approach], t - self.stopped_since[d.track_id])
            line = self.approaches[approach]["stop_line"]
            back_of_car = max(distance_to_line(line, x, y) for x, y in d.corners())
            far_px[approach] = max(far_px[approach], back_of_car)

        self.queued_ids = queued_now
        result = {}
        for a in self.approaches:
            self.recent_counts[a].append(counts[a])
            self.recent_lengths[a].append(far_px[a] / self.px_per_cm)
            result[a] = {
                "count": int(round(statistics.median(self.recent_counts[a]))),
                "queue_cm": round(float(statistics.median(self.recent_lengths[a])), 1),
                "max_wait_s": round(float(waits[a]), 1),
            }
        return result
