"""The controller: reads queue numbers from the hub, asks the Uno for phases.

Run:  python -m controller.controller              (normal, Uno on USB)
      python -m controller.controller --fixed      (baseline run: Uno stays on fixed-time)
      python -m controller.controller --no-arduino (no Uno: a Python copy of its rules runs instead)
      python -m controller.controller --port /dev/cu.usbmodem1101

What goes in:  queue numbers from Lens 2 (via the hub) and the Uno's ST lines.
What goes out: HB / MODE / REQ lines to the Uno, and the lamp state + modelled
               idle numbers to the hub. Nothing from Lens 1 ever comes here.
"""

import argparse
import threading
import time

from common.config import settings
from common.hub_client import HubClient
from common.messages import RunMetrics, SignalState
from controller.optimizer import Optimizer
from controller.serial_link import ModelLink, SerialLink
from metrics.emissions import from_settings


class Controller:
    def __init__(self, cfg, fixed=False, use_model=False, port=None):
        self.cfg = cfg
        self.fixed = fixed
        self.hub = HubClient(cfg["hub_url"])
        self.optimizer = Optimizer(cfg["optimizer"])
        self.lock = threading.Lock()

        self.flow = None
        self.flow_received = 0.0
        self.signal = None           # dict with mode, ns, ew, step_s
        self.signal_received = 0.0
        self.last_posted_signal = 0.0
        self.reason = "starting up"

        self.run_start = time.time()
        self.vehicle_idle_s = 0.0
        self.last_flow_t = None

        if use_model:
            self.link = ModelLink(self.on_line)
            self.source = "model"
        else:
            self.link = SerialLink(self.on_line, port=port, baud=cfg["controller"]["baud"])
            self.source = "arduino"

    # ---- incoming ----

    def on_flow(self, msg):
        now = time.time()
        with self.lock:
            # add up vehicle-seconds of idling: cars waiting x time since last report
            if self.last_flow_t is not None:
                dt = min(max(now - self.last_flow_t, 0.0), 1.0)
                waiting = sum(a["count"] for a in msg["approaches"].values())
                self.vehicle_idle_s += waiting * dt
            self.last_flow_t = now
            self.flow = msg["approaches"]
            self.flow_received = now

    def on_line(self, line):
        if line.startswith("ST,"):
            parts = line.split(",")
            if len(parts) != 5:
                return
            _, mode, ns, ew, secs = parts
            try:
                step_s = float(secs)
            except ValueError:
                return
            changed = self.signal is None or (self.signal["ns"], self.signal["ew"], self.signal["mode"]) != (ns, ew, mode)
            with self.lock:
                self.signal = {"mode": mode, "ns": ns, "ew": ew, "step_s": step_s}
                self.signal_received = time.time()
            if changed or time.time() - self.last_posted_signal > 0.2:
                self.post_signal()
        elif line.startswith("HELLO"):
            print(f"[uno] {line}")
        elif line.startswith("ERR"):
            print(f"[uno] {line}")

    # ---- outgoing ----

    def post_signal(self):
        with self.lock:
            s = dict(self.signal)
            reason = self.reason
        self.last_posted_signal = time.time()
        try:
            msg = SignalState(t=time.time(), mode=s["mode"], ns=s["ns"], ew=s["ew"],
                              step_s=s["step_s"], reason=reason[:160], source=self.source)
        except Exception as e:
            print(f"[controller] odd line from the Uno: {s} ({e})")
            return
        self.hub.post("/api/signal", msg)

    def post_metrics(self):
        with self.lock:
            idle = self.vehicle_idle_s
        modelled = from_settings(idle, self.cfg["emissions"])
        self.hub.post("/api/metrics", RunMetrics(
            t=time.time(), run="fixed" if self.fixed else "auto",
            elapsed_s=round(time.time() - self.run_start, 1),
            vehicle_idle_s=round(idle, 1), **modelled))

    # ---- main loop ----

    def step(self, now, timers):
        ctl = self.cfg["controller"]
        with self.lock:
            signal = dict(self.signal) if self.signal else None
            flow = dict(self.flow) if self.flow else None
            flow_fresh = flow is not None and now - self.flow_received < ctl["flow_stale_s"]

        if now - timers["hb"] >= ctl["heartbeat_every_s"]:
            self.link.send("HB")
            timers["hb"] = now

        if signal is None:
            self.reason = "waiting to hear from the Uno"
            return

        mode = signal["mode"]
        want_auto = not self.fixed and flow_fresh

        if mode == "MANUAL":
            self.reason = "button pressed on the model: fixed-time until it's pressed again"
            return
        if mode == "FAULT":
            self.reason = "the Uno stopped in FAULT (all red). Press its reset button."
            return

        if mode in ("FIXED", "FB") and want_auto and now - timers["mode"] > 1.0:
            self.link.send("MODE AUTO")
            timers["mode"] = now
        if mode == "AUTO" and not want_auto and now - timers["mode"] > 1.0:
            self.link.send("MODE FIXED")
            timers["mode"] = now

        if self.fixed:
            self.reason = "baseline run: fixed-time plan, 10 s green each way"
            return
        if not flow_fresh:
            self.reason = "no queue data from Lens 2, using the fixed-time plan"
            return
        if mode != "AUTO":
            self.reason = "switching to automatic mode"
            return

        if now - timers["decide"] >= ctl["decide_every_s"]:
            timers["decide"] = now
            decision = self.optimizer.decide(flow, signal["ns"], signal["ew"], signal["step_s"])
            if decision is None:
                self.reason = "changing lights (yellow / all-red)"
            else:
                self.link.send(decision.command)
                self.reason = decision.reason

    def run(self):
        self.hub.subscribe("/ws/controller", self.on_flow)
        self.link.start()
        timers = {"hb": 0.0, "mode": 0.0, "decide": 0.0, "metrics": 0.0}
        print("Controller running. Ctrl+C to stop.")
        while True:
            now = time.time()
            self.step(now, timers)
            if now - timers["metrics"] >= 1.0:
                self.post_metrics()
                timers["metrics"] = now
            time.sleep(0.05)


def main():
    parser = argparse.ArgumentParser(description="TwinLens controller")
    parser.add_argument("--fixed", action="store_true", help="baseline run, keep the fixed-time plan")
    parser.add_argument("--no-arduino", action="store_true", help="use the Python copy of the Uno")
    parser.add_argument("--port", help="serial port, if it isn't found automatically")
    args = parser.parse_args()
    try:
        Controller(settings(), fixed=args.fixed, use_model=args.no_arduino, port=args.port).run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
