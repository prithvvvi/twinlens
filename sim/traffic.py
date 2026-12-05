"""A simple traffic model: cars arrive at random, queue on red, leave on green.

Each approach is a queue of arrival times. While its light is green, one car
leaves every `headway_s` seconds. A car that arrives on green with nobody in
front of it drives straight through without stopping.
"""

import random

APPROACHES = ("N", "E", "S", "W")
PHASE_OF = {"N": "NS", "S": "NS", "E": "EW", "W": "EW"}


class TrafficModel:
    def __init__(self, rates_per_s, headway_s=2.0, car_length_cm=8.5, seed=None):
        self.rates = dict(rates_per_s)           # approach -> cars per second
        self.headway = headway_s
        self.car_length_cm = car_length_cm
        self.rng = random.Random(seed)
        self.queues = {a: [] for a in APPROACHES}
        self.next_departure = {a: None for a in APPROACHES}
        self.vehicle_idle_s = 0.0
        self.cars_served = 0
        self.cars_arrived = 0

    def add_car(self, approach, now):
        self.queues[approach].append(now)
        self.cars_arrived += 1

    def step(self, now, dt, lamps):
        """lamps: {"NS": "G"/"Y"/"R", "EW": ...}"""
        for a in APPROACHES:
            green = lamps[PHASE_OF[a]] == "G"
            q = self.queues[a]

            if self.rng.random() < self.rates.get(a, 0.0) * dt:
                self.cars_arrived += 1
                if green and not q:
                    self.cars_served += 1     # drives straight through
                else:
                    q.append(now)

            if green and q:
                if self.next_departure[a] is None:
                    self.next_departure[a] = now + self.headway
                elif now >= self.next_departure[a]:
                    q.pop(0)
                    self.cars_served += 1
                    self.next_departure[a] = now + self.headway if q else None
            else:
                self.next_departure[a] = None

            self.vehicle_idle_s += len(q) * dt

    def flow(self, now):
        return {
            a: {
                "count": len(self.queues[a]),
                "queue_cm": round(len(self.queues[a]) * self.car_length_cm, 1),
                "max_wait_s": round(now - self.queues[a][0], 1) if self.queues[a] else 0.0,
            }
            for a in APPROACHES
        }


PROFILES = {
    # main road (E-W) busy, side road (N-S) quiet. This is the case TwinLens is for.
    "quiet_side": {"E": 1 / 6, "W": 1 / 6, "N": 1 / 40, "S": 1 / 40},
    "balanced": {"E": 1 / 10, "W": 1 / 10, "N": 1 / 10, "S": 1 / 10},
    "rush_hour": {"E": 1 / 4, "W": 1 / 4, "N": 1 / 15, "S": 1 / 15},
    "off": {"E": 0.0, "W": 0.0, "N": 0.0, "S": 0.0},
}
