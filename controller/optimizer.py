"""The signal-timing rules. Runs on the laptop every 0.5 s.

It only ever sees queue numbers (counts, cm, wait) and the lamp colours.
It decides what to ASK the Uno for. The Uno still enforces min green,
max green, yellow and all-red no matter what we ask.

The rules, checked in this order while one road is green:
  1. Starvation guard: if a car on the red road has waited max_wait_s, switch.
  2. Red road empty: keep the green (REST), even past max green.
  3. Green road empty but the red road has cars: switch.
  4. Red road has clearly more demand than the green road: switch.
  5. Otherwise: keep the green a bit longer (up to max green).
"Demand" = cars waiting + wait_weight x the longest wait in seconds.
"""

from dataclasses import dataclass

PHASE_APPROACHES = {"NS": ("N", "S"), "EW": ("E", "W")}


@dataclass
class Decision:
    phase: str
    amount: str        # seconds as text, or "REST"
    reason: str

    @property
    def command(self):
        return f"REQ {self.phase} {self.amount}"


class Optimizer:
    def __init__(self, settings):
        self.min_green = float(settings["min_green_s"])
        self.max_green = float(settings["max_green_s"])
        self.extend = float(settings["extend_s"])
        self.max_wait = float(settings["max_wait_s"])
        self.ratio = float(settings["switch_ratio"])
        self.margin = float(settings["switch_margin"])
        self.wait_weight = float(settings["wait_weight"])

    def cars(self, flow, phase):
        return sum(flow.get(a, {}).get("count", 0) for a in PHASE_APPROACHES[phase])

    def longest_wait(self, flow, phase):
        return max((flow.get(a, {}).get("max_wait_s", 0.0) for a in PHASE_APPROACHES[phase]), default=0.0)

    def demand(self, flow, phase):
        return self.cars(flow, phase) + self.wait_weight * self.longest_wait(flow, phase)

    def decide(self, flow, ns_lamp, ew_lamp, green_s):
        """flow: {"N": {"count":..,"queue_cm":..,"max_wait_s":..}, ...}
        Returns a Decision, or None while the lights are changing (yellow / all-red)."""
        if ns_lamp == "G":
            green, red = "NS", "EW"
        elif ew_lamp == "G":
            green, red = "EW", "NS"
        else:
            return None

        red_cars = self.cars(flow, red)
        green_cars = self.cars(flow, green)
        red_wait = self.longest_wait(flow, red)

        if red_cars > 0 and red_wait >= self.max_wait:
            return Decision(red, str(int(self.min_green)),
                            f"{red} has waited {red_wait:.0f} s, switching so nobody gets stuck")
        if red_cars == 0:
            return Decision(green, "REST", f"no cars waiting on {red}, holding {green} green")
        if green_cars == 0:
            return Decision(red, str(int(self.min_green)),
                            f"{green} is empty and {red_cars} waiting on {red}, switching")

        green_demand = self.demand(flow, green)
        red_demand = self.demand(flow, red)
        if red_demand > self.ratio * green_demand + self.margin:
            return Decision(red, str(int(self.min_green)),
                            f"{red} demand {red_demand:.1f} beats {green} {green_demand:.1f}, switching")

        target = min(self.max_green, max(self.min_green, green_s + self.extend))
        return Decision(green, str(int(round(target))),
                        f"{green_cars} still queued on {green}, extending green to {target:.0f} s")
