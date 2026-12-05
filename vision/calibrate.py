"""Click on the camera picture to mark lane zones, stop lines and the scale.

Run:
  python -m vision.calibrate --lens flow
  python -m vision.calibrate --lens enforcement

Controls in the picture window:
  left click   add a point
  U            undo the last point
  ENTER        done with this step
  Q            quit without saving
"""

import argparse
import math
import time

import cv2
import numpy as np

from common.camera import FrameSource
from common.config import save_yaml, settings
from common.messages import APPROACHES
from vision.detector import background_path_for

WINDOW = "calibrate"
NAMES = {
    "N": "N arm (cars coming from the north, driving south)",
    "E": "E arm (cars coming from the east, driving west)",
    "S": "S arm (cars coming from the south, driving north)",
    "W": "W arm (cars coming from the west, driving east)",
}


class Clicker:
    def __init__(self):
        self.points = []
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(WINDOW, self.on_mouse)

    def on_mouse(self, event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            self.points.append([int(x), int(y)])

    def collect(self, image, how_many, prompt, done_shapes):
        """Wait until the user has clicked how_many points and pressed ENTER."""
        self.points = []
        while True:
            view = image.copy()
            for shape, colour in done_shapes:
                draw_shape(view, shape, colour)
            draw_shape(view, self.points, (0, 200, 255))
            text = f"{prompt}  [{len(self.points)}/{how_many}]  ENTER=done U=undo Q=quit"
            cv2.rectangle(view, (0, 0), (view.shape[1], 36), (0, 0, 0), -1)
            cv2.putText(view, text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
            cv2.imshow(WINDOW, view)
            key = cv2.waitKey(30) & 0xFF
            if key in (ord("u"), ord("U")) and self.points:
                self.points.pop()
            elif key in (ord("q"), ord("Q")):
                raise SystemExit("Quit without saving.")
            elif key in (13, 10) and len(self.points) == how_many:
                return [list(p) for p in self.points]
            if len(self.points) > how_many:
                self.points = self.points[:how_many]


def draw_shape(img, pts, colour):
    if not pts:
        return
    for p in pts:
        cv2.circle(img, tuple(p), 5, colour, -1)
    if len(pts) >= 2:
        closed = len(pts) >= 3
        cv2.polylines(img, [np.array(pts, dtype=np.int32)], closed, colour, 2)


def grab_still(source):
    """Show the live picture until SPACE is pressed, then use that frame."""
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    while True:
        frame, _ = source.read()
        if frame is None:
            continue
        view = frame.copy()
        cv2.putText(view, "Line up the board, then press SPACE", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(30) & 0xFF
        if key == ord(" "):
            return frame
        if key in (ord("q"), ord("Q")):
            raise SystemExit("Quit without saving.")


def choose_roi(frame):
    print("\nDrag a box around the area this lens needs, then press ENTER.")
    print("Press C to skip and use the whole picture.")
    x, y, w, h = cv2.selectROI(WINDOW, frame, showCrosshair=False)
    if w == 0 or h == 0:
        return None
    return [int(x), int(y), int(w), int(h)]


def save_background(source, lens):
    print("\nTake every car off the board, then press B to photograph the empty board.")
    print("(Needed for the backup detector and for auto-labelling.) Press S to skip.")
    while True:
        frame, _ = source.read()
        if frame is None:
            continue
        view = frame.copy()
        cv2.putText(view, "Empty board: press B to save, S to skip", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        cv2.imshow(WINDOW, view)
        key = cv2.waitKey(30) & 0xFF
        if key in (ord("b"), ord("B")):
            cv2.imwrite(str(background_path_for(lens)), frame)
            print(f"Saved {background_path_for(lens).name}")
            return
        if key in (ord("s"), ord("S")):
            return


def calibrate_flow(source):
    frame = grab_still(source)
    roi = choose_roi(frame)
    clicker = Clicker()
    done = []
    approaches = {}
    print("\nFor each arm: click the 4 corners of the lane cars queue in")
    print("(from the stop line back to the edge of the board), then the 2 ends of its stop line.")
    for a in APPROACHES:
        zone = clicker.collect(frame, 4, f"{NAMES[a]}: 4 corners of the queue lane", done)
        done.append((zone, (0, 255, 0)))
        line = clicker.collect(frame, 2, f"{a}: the 2 ends of its stop line", done)
        done.append((line, (0, 0, 255)))
        approaches[a] = {"zone": zone, "stop_line": line}

    print("\nScale: click both ends of something you've measured (a ruler, the board edge).")
    pts = clicker.collect(frame, 2, "Scale: click both ends of a measured distance", done)
    px = math.dist(pts[0], pts[1])
    cv2.destroyWindow(WINDOW)
    cm = float(input(f"How many cm apart are those two points? ({px:.0f} pixels): "))
    return {
        "made": time.strftime("%Y-%m-%d %H:%M"),
        "frame_size": [int(frame.shape[1]), int(frame.shape[0])],
        "roi": roi,
        "px_per_cm": round(px / cm, 3),
        "approaches": approaches,
    }


def calibrate_enforcement(source, approach):
    frame = grab_still(source)
    roi = choose_roi(frame)
    clicker = Clicker()
    print(f"\nClick the 4 corners of the {approach} queue lane, on the side cars wait on.")
    zone = clicker.collect(frame, 4, f"{NAMES[approach]}: 4 corners of the lane before the line", [])
    line = clicker.collect(frame, 2, "The 2 ends of the stop line", [(zone, (0, 255, 0))])
    cv2.destroyWindow(WINDOW)
    return {
        "made": time.strftime("%Y-%m-%d %H:%M"),
        "frame_size": [int(frame.shape[1]), int(frame.shape[0])],
        "roi": roi,
        "approach": approach,
        "zone": zone,
        "stop_line": line,
    }


def main():
    parser = argparse.ArgumentParser(description="Mark lanes and stop lines for one lens")
    parser.add_argument("--lens", choices=["flow", "enforcement"], required=True)
    parser.add_argument("--source", help="camera number, name:<part of name>, or a video file")
    args = parser.parse_args()

    source = FrameSource(args.lens, args.source)
    if args.lens == "flow":
        data = calibrate_flow(source)
    else:
        data = calibrate_enforcement(source, settings()["enforcement"]["approach"])
    path = save_yaml(f"calibration_{args.lens}.yaml", data)
    print(f"Saved {path}")
    save_background(source, args.lens)
    source.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
