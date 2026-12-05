"""Fixed-time vs TwinLens on exactly the same simulated traffic.

Run:  python -m sim.compare                  (city timing, 1 hour, 5 runs)
      python -m sim.compare --profile demo   (our model's demo timing)

Every run uses the same random arrivals for both plans (same seed), so the
only difference is how the lights are timed. The result is saved to
metrics/latest_comparison.json and shown on the dashboard.

These are MODELLED results from a simulation, not measurements.
"""

import argparse
import json
import time

from common.config import ROOT, settings
from controller.optimizer import Optimizer
from metrics.emissions import co2_kg, idle_fuel_litres
from sim.signal_model import SignalModel, Timing
from sim.traffic import TrafficModel

PROFILES = {
    # demo: the same numbers as the Arduino sketch and settings.yaml
    "demo": {
        "timing": Timing(),
        "optimizer": None,  # taken from settings.yaml
        "rates": {"E": 1 / 6, "W": 1 / 6, "N": 1 / 40, "S": 1 / 40},
        "duration_s": 900,
        "label": "Model timing (5-20 s greens, 10 s fixed), busy main road, quiet side road",
    },
    # city: assumed real-world timing and volumes. These are our assumptions, say so.
    "city": {
        "timing": Timing(min_green=10, max_green=60, yellow=4, all_red=2, fixed_green=30),
        "optimizer": {"min_green_s": 10, "max_green_s": 60, "extend_s": 4, "max_wait_s": 90,
                      "switch_ratio": 1.5, "switch_margin": 1.0, "wait_weight": 0.1},
        "rates": {"E": 600 / 3600, "W": 600 / 3600, "N": 60 / 3600, "S": 60 / 3600},
        "duration_s": 3600,
        "label": "Assumed city timing (30 s fixed greens), 600 cars/h each way on the main road, 60 cars/h on the side road",
    },
    # same city timing, but every arm equally busy. Adaptive timing has less to gain here.
    "city_balanced": {
        "timing": Timing(min_green=10, max_green=60, yellow=4, all_red=2, fixed_green=30),
        "optimizer": {"min_green_s": 10, "max_green_s": 60, "extend_s": 4, "max_wait_s": 90,
                      "switch_ratio": 1.5, "switch_margin": 1.0, "wait_weight": 0.1},
        "rates": {"E": 400 / 3600, "W": 400 / 3600, "N": 400 / 3600, "S": 400 / 3600},
        "duration_s": 3600,
        "label": "Assumed city timing (30 s fixed greens), 400 cars/h on every arm",
    },
}


def run(profile, plan, seed, opt_settings):
    tm = profile["timing"]
    signal = SignalModel(timing=tm, now=0.0)
    traffic = TrafficModel(profile["rates"], seed=seed)
    optimizer = Optimizer(opt_settings)
    dt = 0.1
    now = 0.0
    next_decision = 0.0
    lamps = {"NS": "R", "EW": "R"}
    step_s = 0.0
    while now < profile["duration_s"]:
        signal.handle("HB", now)
        if plan == "twinlens":
            if signal.mode != "AUTO":
                signal.handle("MODE AUTO", now)
            elif now >= next_decision:
                next_decision = now + 0.5
                d = optimizer.decide(traffic.flow(now), lamps["NS"], lamps["EW"], step_s)
                if d:
                    signal.handle(d.command, now)
        signal.tick(now)
        lamps = {"NS": signal.ns, "EW": signal.ew}
        step_s = now - signal.step_start
        assert not (signal.ns != "R" and signal.ew != "R"), "conflicting greens!"
        traffic.step(now, dt, lamps)
        now += dt
    return traffic


def main():
    parser = argparse.ArgumentParser(description="Compare fixed-time and TwinLens timing")
    parser.add_argument("--profile", choices=PROFILES, default="city")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    cfg = settings()
    profile = PROFILES[args.profile]
    opt_settings = profile["optimizer"] or cfg["optimizer"]
    em = cfg["emissions"]

    totals = {}
    for plan in ("fixed", "twinlens"):
        idle = served = 0.0
        for seed in range(args.runs):
            t = run(profile, plan, seed, opt_settings)
            idle += t.vehicle_idle_s
            served += t.cars_served
        idle /= args.runs
        served /= args.runs
        fuel = idle_fuel_litres(idle, em["engine_litres"], em["idle_l_per_h_per_litre"])
        totals[plan] = {
            "vehicle_idle_h": round(idle / 3600, 3),
            "avg_wait_s": round(idle / served, 1) if served else 0.0,
            "cars_served": round(served),
            "fuel_l": round(fuel, 3),
            "co2_kg": round(co2_kg(fuel, em["co2_kg_per_l"]), 3),
        }

    f, w = totals["fixed"], totals["twinlens"]
    cut = 100 * (1 - w["vehicle_idle_h"] / f["vehicle_idle_h"]) if f["vehicle_idle_h"] else 0.0
    result = {
        "made": time.strftime("%Y-%m-%d %H:%M"),
        "profile": args.profile,
        "label": profile["label"],
        "duration_s": profile["duration_s"],
        "runs": args.runs,
        "fixed": f,
        "twinlens": w,
        "idle_cut_percent": round(cut, 1),
        "co2_saved_kg": round(f["co2_kg"] - w["co2_kg"], 3),
        "note": "Modelled with a simulation and NRCan idling factors. Not measured.",
    }
    out = ROOT / "metrics" / "latest_comparison.json"
    out.write_text(json.dumps(result, indent=2))

    minutes = profile["duration_s"] / 60
    print(f"\n{profile['label']}")
    print(f"{minutes:.0f} simulated minutes, average of {args.runs} runs\n")
    print(f"{'':22}{'fixed-time':>12}{'TwinLens':>12}")
    for key, name in [("vehicle_idle_h", "idle (vehicle-hours)"), ("avg_wait_s", "avg wait per car (s)"),
                      ("cars_served", "cars served"), ("fuel_l", "idle fuel (L)"), ("co2_kg", "CO2 (kg)")]:
        print(f"{name:22}{f[key]:>12}{w[key]:>12}")
    print(f"\nIdle time cut by {cut:.1f}%  ->  {result['co2_saved_kg']} kg CO2 saved (modelled)")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
