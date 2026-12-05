"""Opening a camera (by name) or a recorded video file, the same way for both lenses."""

import os
import sys
import tempfile
import time
from pathlib import Path

import cv2

from common.config import ROOT, cameras

IS_MAC = sys.platform == "darwin"

# With one phone, both lenses use the same camera. If macOS won't let two
# programs open it at once, set share_from_flow: true for the enforcement lens
# in config/cameras.yaml. Lens 2 then saves its latest frame here and Lens 1
# reads it. Frames only go from Lens 2 to Lens 1, never to the optimizer.
SHARED_FRAME = Path(tempfile.gettempdir()) / "twinlens_shared_frame.jpg"


def list_cameras():
    """Returns [(index, name), ...]. Needs the cv2-enumerate-cameras package."""
    try:
        from cv2_enumerate_cameras import enumerate_cameras
    except ImportError:
        print("cv2-enumerate-cameras isn't installed, so camera names aren't available.")
        return []
    backend = cv2.CAP_AVFOUNDATION if IS_MAC else cv2.CAP_ANY
    return [(cam.index, cam.name) for cam in enumerate_cameras(backend)]


def find_camera_index(name_part):
    for index, name in list_cameras():
        if name_part.lower() in name.lower():
            return index
    return None


def open_capture(index):
    if IS_MAC:
        return cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)
    return cv2.VideoCapture(index)


class FrameSource:
    """Gives frames from a camera or from a video file.

    source can be:
      None            -> use config/cameras.yaml for this lens
      "3"             -> camera number 3
      "name:Camo"     -> first camera whose name contains Camo
      "recordings/x.mp4" -> play a recording (loops forever, at normal speed)
      "shared"        -> the frames Lens 2 is sharing (see SHARED_FRAME above)
    """

    def __init__(self, lens, source=None, loop=True, allow_shared=False):
        self.lens = lens
        self.loop = loop
        self.is_file = False
        cam_cfg = cameras().get(lens, {})
        self.width = int(cam_cfg.get("width") or 1280)
        self.height = int(cam_cfg.get("height") or 720)
        self.is_shared = False

        if source == "shared" or (source is None and allow_shared and cam_cfg.get("share_from_flow")):
            self.is_shared = True
            self.last_mtime = 0.0
            self.description = "frames shared by Lens 2 (start Lens 2 first)"
            return

        if source and not source.startswith("name:") and not source.isdigit():
            path = Path(source)
            if not path.is_absolute():
                path = ROOT / path
            if not path.exists():
                raise SystemExit(f"Can't find the video file {path}")
            self.is_file = True
            self.cap = cv2.VideoCapture(str(path))
            fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
            self.frame_gap = 1.0 / fps
            self.next_frame_time = time.time()
            self.description = f"video file {path.name}"
            return

        if source and source.isdigit():
            index = int(source)
        else:
            name = source[5:] if source else cam_cfg.get("name")
            index = find_camera_index(name) if name else None
            if index is None:
                index = cam_cfg.get("index")
            if index is None:
                raise SystemExit(
                    f"Couldn't find a camera called '{name}'.\n"
                    "Run  python -m vision.list_cameras  to see what's connected, then\n"
                    "put the right name or number in config/cameras.yaml"
                )
        self.cap = open_capture(index)
        if not self.cap.isOpened():
            raise SystemExit(
                f"Camera {index} wouldn't open. On a Mac, check System Settings > "
                "Privacy & Security > Camera and allow Terminal."
            )
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.description = f"camera {index}"

        # the first second of frames is usually dark while the camera adjusts
        warm_up_until = time.time() + 1.0
        while time.time() < warm_up_until:
            self.cap.read()

    def read(self):
        """Returns (frame, timestamp). frame is None if nothing came through."""
        if self.is_shared:
            # wait (up to 2 s) for Lens 2 to save a newer frame
            give_up = time.time() + 2.0
            while time.time() < give_up:
                try:
                    mtime = SHARED_FRAME.stat().st_mtime
                except FileNotFoundError:
                    mtime = 0.0
                if mtime > self.last_mtime:
                    frame = cv2.imread(str(SHARED_FRAME))
                    if frame is not None:
                        self.last_mtime = mtime
                        return frame, time.time()
                time.sleep(0.01)
            return None, time.time()

        if self.is_file:
            # play at the video's own speed so timings (waits, speeds) stay real
            delay = self.next_frame_time - time.time()
            if delay > 0:
                time.sleep(delay)
            self.next_frame_time = max(self.next_frame_time + self.frame_gap, time.time())
            ok, frame = self.cap.read()
            if not ok and self.loop:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self.cap.read()
            return (frame if ok else None), time.time()

        ok, frame = self.cap.read()
        return (frame if ok else None), time.time()

    def release(self):
        if not self.is_shared:
            self.cap.release()


class FrameSharer:
    """Lens 2 uses this to hand its frames to Lens 1 when they share one phone."""

    def __init__(self, max_fps=15):
        self.gap = 1.0 / max_fps
        self.last = 0.0
        self.tmp = SHARED_FRAME.with_name("twinlens_shared_frame.tmp.jpg")

    def write(self, frame):
        now = time.time()
        if now - self.last < self.gap:
            return
        self.last = now
        cv2.imwrite(str(self.tmp), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        os.replace(self.tmp, SHARED_FRAME)  # swap in one step so Lens 1 never reads half a file


def sharing_enabled():
    return bool(cameras().get("enforcement", {}).get("share_from_flow"))


class Recorder:
    """Saves the raw camera picture to recordings/ so we have backup clips for the demo."""

    def __init__(self, lens, frame_size, fps=20):
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.path = ROOT / "recordings" / f"{lens}_{stamp}.mp4"
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self.writer = cv2.VideoWriter(str(self.path), fourcc, fps, frame_size)
        print(f"Recording to {self.path}")

    def write(self, frame):
        self.writer.write(frame)

    def close(self):
        self.writer.release()
