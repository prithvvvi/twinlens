"""Simulation mode: fake traffic instead of Lens 2, for testing and as a demo backup.

Run (with the hub and controller running):  python -m sim.simulator

It reads the real light colours from the hub (so it works with the Uno or
with --no-arduino), moves pretend cars, and sends queue numbers to the hub
exactly like Lens 2 does.

Keys in the window:
  N E S W   add one car on that arm
  1         busy main road, quiet side road (default)
  2         balanced traffic
  3         rush hour
  0         no new cars
  Q         quit
"""

import argparse
import time

import cv2
import numpy as np

from common.config import settings
from common.hub_client import HubClient
from common.messages import FlowReport, Heartbeat
from sim.traffic import PROFILES, TrafficModel

LAMP_BGR = {"G": (0, 190, 0), "Y": (0, 210, 255), "R": (0, 0, 230)}
KEYS = {ord("n"): "N", ord("e"): "E", ord("s"): "S", ord("w"): "W"}
PROFILE_KEYS = {ord("1"): "quiet_side", ord("2"): "balanced", ord("3"): "rush_hour", ord("0"): "off"}


def draw(traffic, lamps, profile, now):
    img = np.full((520, 760, 3), 245, np.uint8)
    cv2.rectangle(img, (0, 200), (760, 320), (90, 90, 90), -1)    # E-W road
    cv2.rectangle(img, (320, 0), (440, 520), (90, 90, 90), -1)    # N-S road
    car = (40, 120, 230)
    # queued cars drawn back from each stop line
    for i in range(len(traffic.queues["W"])):
        x = 300 - 34 * (i + 1)
        cv2.rectangle(img, (x, 268), (x + 28, 288), car, -1)
    for i in range(len(traffic.queues["E"])):
        x = 460 + 34 * i
        cv2.rectangle(img, (x, 232), (x + 28, 252), car, -1)
    for i in range(len(traffic.queues["N"])):
        y = 180 - 34 * (i + 1)
        cv2.rectangle(img, (342, y), (362, y + 28), car, -1)
    for i in range(len(traffic.queues["S"])):
        y = 340 + 34 * i
        cv2.rectangle(img, (398, y), (418, y + 28), car, -1)
    # the lights
    cv2.circle(img, (470, 180), 14, LAMP_BGR[lamps["EW"]], -1)
    cv2.circle(img, (290, 340), 14, LAMP_BGR[lamps["EW"]], -1)
    cv2.circle(img, (290, 180), 14, LAMP_BGR[lamps["NS"]], -1)
    cv2.circle(img, (470, 340), 14, LAMP_BGR[lamps["NS"]], -1)
    flow = traffic.flow(now)
    for a, (x, y) in {"N": (450, 30), "S": (450, 500), "W": (10, 190), "E": (600, 340)}.items():
        cv2.putText(img, f"{a}: {flow[a]['count']} cars, {flow[a]['max_wait_s']:.0f} s",
                    (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (30, 30, 30), 1, cv2.LINE_AA)
    cv2.putText(img, f"SIMULATION  traffic: {profile}   keys N E S W add a car, 1 2 3 0 traffic, Q quit",
                (10, 515), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 60, 60), 1, cv2.LINE_AA)
    return img


def main():
    parser = argparse.ArgumentParser(description="TwinLens traffic simulator (replaces Lens 2)")
    parser.add_argument("--no-window", action="store_true", help="run without the picture")
    parser.add_argument("--traffic", choices=list(PROFILES), default="quiet_side")
    args = parser.parse_args()
    cfg = settings()
    hub = HubClient(cfg["hub_url"])
    profile = args.traffic
    traffic = TrafficModel(PROFILES[profile])
    lamps = {"NS": "R", "EW": "R"}
    last = time.time()
    last_report = last_poll = last_beat = 0.0
    print("Simulator running. Click the window, then use the keys listed at the bottom.")

    while True:
        now = time.time()
        dt = now - last
        last = now

        if now - last_poll > 0.1:
            st = hub.get("/api/state")
            if st and st.get("signal"):
                lamps = {"NS": st["signal"]["ns"], "EW": st["signal"]["ew"]}
            last_poll = now

        traffic.step(now, dt, lamps)

        if now - last_report >= cfg["flow"]["report_every_s"]:
            hub.post("/api/flow", FlowReport(t=now, approaches=traffic.flow(now)))
            last_report = now
        if now - last_beat > 1.0:
            hub.post("/api/heartbeat", Heartbeat(service="simulator", t=now))
            last_beat = now

        if args.no_window:
            time.sleep(0.03)
            continue
        cv2.imshow("TwinLens simulator", draw(traffic, lamps, profile, now))
        key = cv2.waitKey(30) & 0xFF
        key_lower = ord(chr(key).lower()) if 0 < key < 128 else key
        if key_lower == ord("q"):
            break
        if key_lower in KEYS:
            traffic.add_car(KEYS[key_lower], now)
        if key in PROFILE_KEYS:
            profile = PROFILE_KEYS[key]
            traffic.rates = dict(PROFILES[profile])

    cv2.destroyAllWindows()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
