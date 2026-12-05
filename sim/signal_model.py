"""A Python copy of the Arduino's signal rules.

Used for:
  - running the whole system without the Uno (python -m controller.controller --no-arduino)
  - the fixed-time vs TwinLens comparison (sim/compare.py)
  - tests that check the rules can never be broken

It understands the same serial commands and prints the same ST lines as
arduino/twinlens_controller/twinlens_controller.ino. If you change the timing
there, change it here too.
"""

from dataclasses import dataclass


@dataclass
class Timing:
    min_green: float = 5.0
    max_green: float = 20.0
    yellow: float = 2.0
    all_red: float = 1.0
    fixed_green: float = 10.0
    startup_all_red: float = 2.0
    watchdog: float = 2.0
    rest_fresh: float = 1.5
    report_every: float = 0.2


DEMO_TIMING = Timing()


class SignalModel:
    def __init__(self, timing=DEMO_TIMING, now=0.0):
        self.tm = timing
        self.green_phase = "EW"
        self.next_phase = "NS"
        self.step = "ALL_RED"
        self.mode = "FIXED"
        self.step_start = now
        self.all_red_length = timing.startup_all_red
        self.green_target = timing.fixed_green
        self.rest = False
        self.last_rest = -1e9
        self.last_valid = now
        self.last_report = -1e9
        self.report_now = True
        self.ns, self.ew = "R", "R"
        self.button_latched = False

    # ---- same logic as the sketch ----

    def set_mode(self, mode):
        if self.mode == mode or self.mode == "FAULT":
            return
        self.mode = mode
        self.rest = False
        if self.step == "GREEN":
            self.green_target = self.tm.fixed_green
        self.report_now = True

    def lamps(self):
        ns = ew = "R"
        if self.step == "GREEN":
            if self.green_phase == "NS":
                ns = "G"
            else:
                ew = "G"
        elif self.step == "YELLOW":
            if self.green_phase == "NS":
                ns = "Y"
            else:
                ew = "Y"
        if self.mode == "FAULT" or (ns != "R" and ew != "R"):
            self.mode = "FAULT"
            ns = ew = "R"
        return ns, ew

    def green_should_end(self, now):
        elapsed = now - self.step_start
        if elapsed < self.tm.min_green:
            return False
        if self.mode != "AUTO":
            return elapsed >= self.tm.fixed_green
        if self.rest and now - self.last_rest < self.tm.rest_fresh:
            return False
        if elapsed >= self.tm.max_green:
            return True
        target = min(max(self.green_target, self.tm.min_green), self.tm.max_green)
        return elapsed >= target

    def tick(self, now):
        """Advance the lights to time `now`. Returns any ST lines to 'print'."""
        if self.mode == "AUTO" and now - self.last_valid > self.tm.watchdog:
            self.set_mode("FB")

        if self.mode != "FAULT":
            elapsed = now - self.step_start
            if self.step == "GREEN":
                if self.green_should_end(now):
                    self.step, self.step_start, self.report_now = "YELLOW", now, True
            elif self.step == "YELLOW":
                if elapsed >= self.tm.yellow:
                    self.step, self.step_start = "ALL_RED", now
                    self.all_red_length = self.tm.all_red
                    self.next_phase = "EW" if self.green_phase == "NS" else "NS"
                    self.report_now = True
            else:
                if elapsed >= self.all_red_length:
                    self.green_phase = self.next_phase
                    self.step, self.step_start = "GREEN", now
                    self.green_target = self.tm.fixed_green
                    self.rest = False
                    self.report_now = True

        ns, ew = self.lamps()
        if (ns, ew) != (self.ns, self.ew):
            self.report_now = True
        self.ns, self.ew = ns, ew

        if self.report_now or now - self.last_report >= self.tm.report_every:
            self.last_report = now
            self.report_now = False
            return [f"ST,{self.mode},{ns},{ew},{now - self.step_start:.1f}"]
        return []

    def handle(self, line, now):
        parts = line.strip().split()
        if not parts:
            return []
        cmd = parts[0]
        if cmd == "HB":
            self.last_valid = now
        elif cmd == "PING":
            self.last_valid = now
            return ["PONG"]
        elif cmd == "MODE" and len(parts) > 1 and parts[1] in ("AUTO", "FIXED"):
            self.last_valid = now
            if not self.button_latched:
                self.set_mode(parts[1])
        elif cmd == "REQ" and len(parts) >= 3 and parts[1] in ("NS", "EW"):
            self.last_valid = now
            if self.mode != "AUTO" or self.step != "GREEN":
                return []
            if parts[1] == self.green_phase:
                if parts[2] == "REST":
                    self.rest, self.last_rest = True, now
                else:
                    self.rest = False
                    try:
                        self.green_target = max(0.0, min(float(int(parts[2])), 600.0))
                    except ValueError:
                        return ["ERR,bad number"]
            else:
                self.rest = False
                self.green_target = self.tm.min_green
        else:
            return ["ERR,unknown command"]
        return []

    def press_button(self):
        self.button_latched = not self.button_latched
        self.set_mode("MANUAL" if self.button_latched else "FIXED")
