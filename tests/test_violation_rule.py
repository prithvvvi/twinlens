from enforcement.violation_rule import RedLightRule
from vision.detector import Detection

# west approach: cars drive left to right (east), stop line is vertical at x=300
ZONE = [[0, 200], [290, 200], [290, 260], [0, 260]]
LINE = [[300, 190], [300, 270]]


def car(track_id, cx, cy=230):
    return Detection(track_id, cx - 20, cy - 10, cx + 20, cy + 10)


def drive(rule, track_id, xs, t0, dt=0.1):
    flagged, t = [], t0
    for x in xs:
        flagged += rule.update(t, [car(track_id, x)])
        t += dt
    return flagged, t


def test_running_the_red_is_flagged_once():
    rule = RedLightRule(ZONE, LINE, grace_s=0.3)
    rule.set_lamp("R", 0.0)
    flagged, _ = drive(rule, 1, [250, 280, 295, 305, 320, 340, 360], t0=1.0)
    assert flagged == [1]


def test_crossing_on_green_or_yellow_is_fine():
    for lamp in ("G", "Y"):
        rule = RedLightRule(ZONE, LINE)
        rule.set_lamp(lamp, 0.0)
        flagged, _ = drive(rule, 1, [250, 290, 310, 340], t0=1.0)
        assert flagged == []


def test_car_already_past_the_line_when_red_starts():
    rule = RedLightRule(ZONE, LINE)
    rule.set_lamp("Y", 0.0)
    drive(rule, 1, [280, 295, 310], t0=0.0)      # crosses on yellow
    rule.set_lamp("R", 1.0)
    flagged, _ = drive(rule, 1, [330, 360], t0=1.5)
    assert flagged == []


def test_grace_period_right_after_red():
    rule = RedLightRule(ZONE, LINE, grace_s=0.3)
    rule.set_lamp("R", 1.0)
    flagged, _ = drive(rule, 1, [295, 305], t0=1.0)  # crosses 0.1 s after red
    assert flagged == []


def test_crossing_outside_the_lane_does_not_count():
    rule = RedLightRule(ZONE, LINE, line_margin=0.15)
    rule.set_lamp("R", 0.0)
    flags = []
    t = 1.0
    for x in [280, 295, 305, 320]:
        flags += rule.update(t, [car(5, x, cy=450)])  # far below the end of the stop line
        t += 0.1
    assert flags == []


def test_waiting_car_is_not_flagged():
    rule = RedLightRule(ZONE, LINE)
    rule.set_lamp("R", 0.0)
    flagged, _ = drive(rule, 1, [280, 285, 288, 288, 288], t0=1.0)
    assert flagged == []
