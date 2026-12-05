"""Step 1 of training: take photos of our toy cars on the board.

Run:  python -m vision.train.capture --lens flow
Press SPACE to save a photo, Q to stop. Move the cars between photos:
different spots, angles, gaps, and some cars touching. Aim for 100-150.
Photos go to vision/train/raw/
"""

import argparse

import cv2

from common.camera import FrameSource
from common.config import ROOT

RAW_DIR = ROOT / "vision" / "train" / "raw"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens", choices=["flow", "enforcement"], default="flow")
    parser.add_argument("--source")
    args = parser.parse_args()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    count = len(list(RAW_DIR.glob("*.jpg")))
    source = FrameSource(args.lens, args.source)
    print("SPACE = save photo, Q = stop")
    while True:
        frame, _ = source.read()
        if frame is None:
            continue
        view = frame.copy()
        cv2.putText(view, f"{count} photos   SPACE=save  Q=stop", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow("capture", view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord(" "):
            count += 1
            path = RAW_DIR / f"{args.lens}_{count:04d}.jpg"
            cv2.imwrite(str(path), frame)
            print(f"saved {path.name}")
        elif key in (ord("q"), ord("Q")):
            break
    source.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
