"""Quick check: does the detector see our toy cars? No calibration needed.

Run:  python -m vision.try_detector --lens flow
      python -m vision.try_detector --lens flow --mode bgsub

Boxes are drawn with their track ID. Q to quit.
"""

import argparse
import time

import cv2

from common.camera import FrameSource
from common.config import settings
from vision.detector import BackgroundTracker, draw_detections, make_detector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens", choices=["flow", "enforcement"], default="flow")
    parser.add_argument("--mode", choices=["yolo", "bgsub"])
    parser.add_argument("--source")
    args = parser.parse_args()

    cfg = settings()
    if args.mode:
        cfg["detector"]["mode"] = args.mode
    source = FrameSource(args.lens, args.source)
    detector = make_detector(cfg, args.lens)
    last = time.time()
    fps = 0.0
    print("Q = quit" + (", B = photograph the empty board" if isinstance(detector, BackgroundTracker) else ""))
    while True:
        frame, t = source.read()
        if frame is None:
            continue
        dets = detector.update(frame)
        fps = 0.9 * fps + 0.1 / max(t - last, 1e-3)
        last = t
        draw_detections(frame, dets)
        cv2.putText(frame, f"{len(dets)} cars  {fps:.0f} fps", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow("try detector", frame)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q")):
            break
        if key in (ord("b"), ord("B")) and isinstance(detector, BackgroundTracker):
            detector.set_background(frame)
    source.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
