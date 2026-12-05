"""Lens 1: watches one stop line and logs toy cars that run the red.

Run:  python -m enforcement.enforcement_service
      python -m enforcement.enforcement_service --source recordings/enforcement_xxx.mp4

It is only told the light colour for its own approach. It sends violation
events to the hub, which shows them on the dashboard only. Photos stay in
enforcement/evidence/ on this laptop. Nothing from here ever reaches the
signal optimizer.

Keys in the window: Q quit, B retake the empty-board photo (bgsub mode only)
"""

import argparse
import time

import cv2
import numpy as np

from common.camera import FrameSource, Recorder
from common.config import ROOT, require_calibration, settings
from common.geometry import crop, roi_offset
from common.hub_client import HubClient
from common.messages import Heartbeat, ViolationEvent
from enforcement.violation_rule import RedLightRule
from vision.detector import BackgroundTracker, draw_detections, make_detector

EVIDENCE_DIR = ROOT / "enforcement" / "evidence"
LAMP_COLOURS = {"G": (0, 200, 0), "Y": (0, 220, 255), "R": (0, 0, 255), None: (128, 128, 128)}


def save_evidence(frame, roi, detection, lamp_text, track_id):
    img = crop(frame, roi).copy()
    dx, dy = roi_offset(roi)
    d = detection.shifted(-dx, -dy)
    cv2.rectangle(img, (int(d.x1), int(d.y1)), (int(d.x2), int(d.y2)), (0, 0, 255), 3)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    cv2.putText(img, f"{stamp}  {lamp_text}  car {track_id}", (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2, cv2.LINE_AA)
    name = f"{time.strftime('%Y%m%d_%H%M%S')}_{track_id}.jpg"
    cv2.imwrite(str(EVIDENCE_DIR / name), img)
    return name


def main():
    parser = argparse.ArgumentParser(description="TwinLens Lens 1 (red-light enforcement)")
    parser.add_argument("--source", help="camera number, name:<part of name>, or a video file")
    parser.add_argument("--record", action="store_true", help="save the raw video to recordings/")
    parser.add_argument("--no-window", action="store_true")
    args = parser.parse_args()

    cfg = settings()
    cal = require_calibration("enforcement")
    approach = cal["approach"]
    roi = cal.get("roi")
    dx, dy = roi_offset(roi)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

    source = FrameSource("enforcement", args.source, allow_shared=True)
    detector = make_detector(cfg, "enforcement", roi)
    rule = RedLightRule(cal["zone"], cal["stop_line"],
                        grace_s=cfg["enforcement"]["grace_s"],
                        line_margin=cfg["enforcement"]["line_margin"])
    hub = HubClient(cfg["hub_url"])

    def on_lamp(msg):
        if msg.get("approach") == approach:
            rule.set_lamp(msg["lamp"], msg["since"])

    hub.subscribe("/ws/enforcement", on_lamp)

    next_id = len(list(EVIDENCE_DIR.glob("*.jpg"))) + 1
    recorder = None
    last_beat = 0.0
    flash_until = 0.0
    print(f"Lens 1 watching approach {approach} on {source.description}. Press Q to stop.")

    try:
        while True:
            frame, t = source.read()
            if frame is None:
                time.sleep(0.01)
                continue
            if args.record and recorder is None:
                recorder = Recorder("enforcement", (frame.shape[1], frame.shape[0]))
            if recorder:
                recorder.write(frame)

            detections = [d.shifted(dx, dy) for d in detector.update(crop(frame, roi))]
            for track_id in rule.update(t, detections):
                d = next(x for x in detections if x.track_id == track_id)
                photo = save_evidence(frame, roi, d, f"approach {approach} RED", track_id)
                hub.post("/api/violation", ViolationEvent(
                    id=next_id, t=time.time(), approach=approach, track=track_id, photo=photo))
                print(f"Violation {next_id}: car {track_id} ran the red ({photo})")
                next_id += 1
                flash_until = t + 1.0

            if t - last_beat > 1.0:
                hub.post("/api/heartbeat", Heartbeat(service="enforcement", t=time.time()))
                last_beat = t

            if not args.no_window:
                view = frame.copy()
                (x1, y1), (x2, y2) = cal["stop_line"]
                cv2.polylines(view, [np.array(cal["zone"], dtype=np.int32)], True, (0, 200, 0), 2)
                cv2.line(view, (x1, y1), (x2, y2), LAMP_COLOURS.get(rule.lamp), 4)
                draw_detections(view, detections, highlight=rule.flagged)
                lamp_word = {"G": "GREEN", "Y": "YELLOW", "R": "RED"}.get(rule.lamp, "no signal yet")
                cv2.putText(view, f"{approach} light: {lamp_word}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, LAMP_COLOURS.get(rule.lamp), 2)
                if t < flash_until:
                    cv2.putText(view, "RED LIGHT VIOLATION", (10, 70),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 255), 3)
                cv2.imshow("Lens 1 - enforcement", view)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("q"), ord("Q")):
                    break
                if key in (ord("b"), ord("B")) and isinstance(detector, BackgroundTracker):
                    detector.set_background(frame)
    except KeyboardInterrupt:
        pass
    finally:
        if recorder:
            recorder.close()
        source.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
