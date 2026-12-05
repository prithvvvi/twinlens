"""Lens 2: watches the whole intersection and sends queue numbers to the hub.

Run:  python -m flow.queue_service
      python -m flow.queue_service --source recordings/flow_xxx.mp4   (replay mode)
      python -m flow.queue_service --record                            (save a backup clip)

Only numbers leave this program: car counts, queue length in cm and the
longest wait in seconds, for each approach. No pictures, no track IDs.

Keys in the window: Q quit, B retake the empty-board photo (bgsub mode only)
"""

import argparse
import time

import cv2
import numpy as np

from common.camera import FrameSharer, FrameSource, Recorder, sharing_enabled
from common.config import require_calibration, settings
from common.geometry import crop, roi_offset
from common.hub_client import HubClient
from common.messages import FlowReport
from flow.queue_metrics import QueueMeter
from vision.detector import BackgroundTracker, draw_detections, make_detector

COLOURS = {"N": (255, 128, 0), "E": (0, 200, 0), "S": (200, 0, 200), "W": (0, 160, 255)}


def draw_overlay(img, cal, flows, detections, queued_ids, fps):
    for a, cfg in cal["approaches"].items():
        c = COLOURS[a]
        cv2.polylines(img, [np.array(cfg["zone"], dtype=np.int32)], True, c, 2)
        (x1, y1), (x2, y2) = cfg["stop_line"]
        cv2.line(img, (x1, y1), (x2, y2), (0, 0, 255), 3)
        f = flows.get(a, {})
        label = f"{a}: {f.get('count', 0)} cars  {f.get('queue_cm', 0):.0f} cm  {f.get('max_wait_s', 0):.0f} s"
        x, y = cfg["zone"][0]
        cv2.putText(img, label, (x, max(y - 8, 20)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, c, 2, cv2.LINE_AA)
    draw_detections(img, detections, highlight=queued_ids)
    cv2.putText(img, f"{fps:.0f} fps", (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)


def main():
    parser = argparse.ArgumentParser(description="TwinLens Lens 2 (queue counting)")
    parser.add_argument("--source", help="camera number, name:<part of name>, or a video file")
    parser.add_argument("--record", action="store_true", help="save the raw video to recordings/")
    parser.add_argument("--no-window", action="store_true", help="don't show the picture")
    args = parser.parse_args()

    cfg = settings()
    cal = require_calibration("flow")
    roi = cal.get("roi")
    dx, dy = roi_offset(roi)

    source = FrameSource("flow", args.source)
    detector = make_detector(cfg, "flow", roi)
    meter = QueueMeter(cal, cfg["flow"])
    hub = HubClient(cfg["hub_url"])
    recorder = None
    sharer = FrameSharer() if sharing_enabled() else None
    if sharer:
        print("Sharing frames with Lens 1 (share_from_flow is on).")
    every = cfg["flow"]["report_every_s"]
    last_report = 0.0
    fps, last_frame_t = 0.0, time.time()
    print(f"Lens 2 running on {source.description}. Press Q in the window to stop.")

    try:
        while True:
            frame, t = source.read()
            if frame is None:
                time.sleep(0.01)
                continue
            if args.record and recorder is None:
                recorder = Recorder("flow", (frame.shape[1], frame.shape[0]))
            if recorder:
                recorder.write(frame)
            if sharer:
                sharer.write(frame)

            detections = [d.shifted(dx, dy) for d in detector.update(crop(frame, roi))]
            flows = meter.update(t, detections)

            if t - last_report >= every:
                hub.post("/api/flow", FlowReport(t=time.time(), approaches=flows))
                last_report = t

            fps = 0.9 * fps + 0.1 / max(t - last_frame_t, 1e-3)
            last_frame_t = t

            if not args.no_window:
                view = frame.copy()
                draw_overlay(view, cal, flows, detections, meter.queued_ids, fps)
                cv2.imshow("Lens 2 - flow", view)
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
