"""The timing rules can't be broken, whatever the laptop asks for.

These test sim/signal_model.py, which copies the Arduino sketch line for line.
(tests/firmware/ checks the real sketch the same way.)
"""

import random

from sim.signal_model import SignalModel, Timing

TM = Timing()


def run(model, seconds, now, send=None, every=0.5, dt=0.05):
    """Tick the model, optionally sending a command every `every` seconds.
    Returns the list of (time, ns, ew) and the new time."""
    history = []
    next_send = now
    end = now + seconds
    while now < end:
        if send and now >= next_send:
            model.handle(send() if callable(send) else send, now)
            next_send = now + every
        model.tick(now)
        history.append((now, model.ns, model.ew))
        now += dt
    return history, now


def green_lengths(history, phase):
    idx = 1 if phase == "NS" else 2
    lengths, start = [], None
    for t, *lamps in history:
        on = lamps[idx - 1] == "G"
        if on and start is None:
            start = t
        if not on and start is not None:
            lengths.append(t - start)
            start = None
    return lengths


def test_starts_all_red_then_ns_green():
    m = SignalModel(now=0.0)
    m.tick(0.0)
    assert (m.ns, m.ew) == ("R", "R")
    m.tick(2.05)
    assert m.ns == "G"


def test_never_two_roads_moving_with_random_requests():
    rng = random.Random(1)
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    commands = ["REQ NS 3", "REQ EW 3", "REQ NS REST", "REQ EW REST", "REQ NS 60", "REQ EW 0", "HB", "MODE FIXED", "MODE AUTO"]
    history, _ = run(m, 3600, 0.0, send=lambda: rng.choice(commands), every=0.3)
    for t, ns, ew in history:
        assert not (ns != "R" and ew != "R"), f"conflict at {t:.2f}"


def test_min_green_always_runs():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    history, _ = run(m, 120, 0.0, send=lambda: "REQ EW 1" if m.ns == "G" else "REQ NS 1")
    for length in green_lengths(history, "NS")[1:] + green_lengths(history, "EW"):
        assert length >= TM.min_green - 0.06


def test_max_green_unless_resting():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    history, now = run(m, 100, 0.0, send=lambda: "REQ NS 600" if m.ns == "G" else "REQ EW 600")
    assert max(green_lengths(history, "NS") + green_lengths(history, "EW")) <= TM.max_green + 0.06


def test_rest_holds_green_past_max():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    _, now = run(m, 3, 0.0, send="HB")
    assert m.ns == "G"
    history, now = run(m, 45, now, send="REQ NS REST")
    assert all(ns == "G" for _, ns, _ in history)


def test_rest_expires_if_the_laptop_stops_asking():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    _, now = run(m, 25, 0.0, send="REQ NS REST")
    assert m.ns == "G"
    _, now = run(m, 3, now, send="HB")   # heartbeats but no more REST
    assert m.ns != "G"


def test_watchdog_falls_back_to_fixed_time():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    _, now = run(m, 10, 0.0, send="HB")
    assert m.mode == "AUTO"
    history, now = run(m, 60, now)       # laptop goes silent
    assert m.mode == "FB"
    for length in green_lengths(history, "NS")[1:] + green_lengths(history, "EW")[1:]:
        assert abs(length - TM.fixed_green) < 0.11


def test_button_beats_the_laptop():
    m = SignalModel(now=0.0)
    m.handle("MODE AUTO", 0.0)
    m.press_button()
    m.handle("MODE AUTO", 1.0)
    assert m.mode == "MANUAL"
    m.press_button()
    assert m.mode == "FIXED"
    m.handle("MODE AUTO", 2.0)
    assert m.mode == "AUTO"
