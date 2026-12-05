from flow.queue_metrics import QueueMeter
from vision.detector import Detection

CAL = {
    "px_per_cm": 10.0,
    "approaches": {
        "W": {"zone": [[0, 200], [290, 200], [290, 260], [0, 260]], "stop_line": [[300, 190], [300, 270]]},
        "E": {"zone": [[500, 140], [800, 140], [800, 200], [500, 200]], "stop_line": [[490, 130], [490, 210]]},
    },
}
SETTINGS = {"stopped_speed_cm_s": 2.0, "speed_window_s": 0.5, "smooth_reports": 1}


def car(tid, cx, cy=230):
    return Detection(tid, cx - 30, cy - 12, cx + 30, cy + 12)


def test_stopped_cars_in_the_zone_are_queued():
    m = QueueMeter(CAL, SETTINGS)
    t = 0.0
    for _ in range(10):
        out = m.update(t, [car(1, 250), car(2, 170)])
        t += 0.1
    assert out["W"]["count"] == 2
    # back of the farther car is at x=140, the line is at x=300 -> 160 px = 16 cm
    assert out["W"]["queue_cm"] == 16.0
    assert out["E"]["count"] == 0


def test_moving_cars_are_not_queued():
    m = QueueMeter(CAL, SETTINGS)
    t, x = 0.0, 50
    for _ in range(10):
        out = m.update(t, [car(1, x)])
        t += 0.1
        x += 10   # 10 px per 0.1 s = 10 cm/s
    assert out["W"]["count"] == 0


def test_wait_time_counts_up():
    m = QueueMeter(CAL, SETTINGS)
    t = 0.0
    for _ in range(31):
        out = m.update(t, [car(1, 250)])
        t += 0.1
    assert 2.4 <= out["W"]["max_wait_s"] <= 2.7


def test_shared_frames_reach_lens_1(tmp_path, monkeypatch):
    import numpy as np
    from common import camera

    monkeypatch.setattr(camera, "SHARED_FRAME", tmp_path / "shared.jpg")
    sharer = camera.FrameSharer(max_fps=100)
    sharer.tmp = tmp_path / "shared.tmp.jpg"
    frame = np.full((72, 128, 3), 200, np.uint8)
    sharer.write(frame)
    source = camera.FrameSource("enforcement", "shared")
    got, _ = source.read()
    assert got is not None and got.shape == frame.shape
