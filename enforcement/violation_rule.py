"""The red-light rule.

A car runs the red if its centre crosses the stop line while the light is red,
and it was still behind the line when the red started. Each car (track ID)
can only be flagged once. Cars already past the line when the red started
were legally in the intersection, so they're never flagged.
"""

import threading

from common.geometry import centroid, position_along, side_of_line


class RedLightRule:
    def __init__(self, zone, stop_line, grace_s=0.3, line_margin=0.15):
        self.stop_line = stop_line
        self.grace_s = grace_s
        self.line_margin = line_margin
        # which side of the line is "behind" it? The side the waiting lane is on.
        zx, zy = centroid(zone)
        self.behind_sign = 1.0 if side_of_line(stop_line, zx, zy) > 0 else -1.0

        self.lamp = None          # None until the hub tells us
        self.red_since = None
        self.last_side = {}       # track id -> + behind the line, - past it
        self.past_at_red = set()
        self.flagged = set()
        self.lock = threading.Lock()

    def behind(self, x, y):
        return self.behind_sign * side_of_line(self.stop_line, x, y)

    def set_lamp(self, lamp, t):
        with self.lock:
            if lamp == "R" and self.lamp != "R":
                self.red_since = t
                self.past_at_red = {tid for tid, s in self.last_side.items() if s <= 0}
            if lamp != "R":
                self.red_since = None
            self.lamp = lamp

    def update(self, t, detections):
        """Returns the track IDs that ran the red in this frame."""
        new_violations = []
        with self.lock:
            for d in detections:
                s = self.behind(d.cx, d.cy)
                prev = self.last_side.get(d.track_id)
                self.last_side[d.track_id] = s
                if prev is None or not (prev > 0 >= s):
                    continue  # didn't cross the line this frame
                along = position_along(self.stop_line, d.cx, d.cy)
                if along < -self.line_margin or along > 1 + self.line_margin:
                    continue  # crossed the line's extension, not the lane
                if self.lamp != "R" or self.red_since is None:
                    continue
                if t - self.red_since < self.grace_s:
                    continue
                if d.track_id in self.past_at_red or d.track_id in self.flagged:
                    continue
                self.flagged.add(d.track_id)
                new_violations.append(d.track_id)

            # don't let these sets grow forever
            if len(self.last_side) > 500:
                live = {d.track_id for d in detections}
                self.last_side = {k: v for k, v in self.last_side.items() if k in live}
        return new_violations
