"""Loading and saving the YAML files in config/."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"


def load_yaml(name):
    path = CONFIG_DIR / name
    if not path.exists():
        return None
    with open(path) as f:
        return yaml.safe_load(f) or {}


def save_yaml(name, data):
    path = CONFIG_DIR / name
    with open(path, "w") as f:
        yaml.safe_dump(data, f, sort_keys=False)
    return path


def settings():
    data = load_yaml("settings.yaml")
    if data is None:
        raise SystemExit("config/settings.yaml is missing")
    return data


def cameras():
    return load_yaml("cameras.yaml") or {}


def calibration(lens):
    """lens is 'flow' or 'enforcement'. Returns None if it hasn't been calibrated yet."""
    return load_yaml(f"calibration_{lens}.yaml")


def require_calibration(lens):
    cal = calibration(lens)
    if not cal:
        raise SystemExit(
            f"No calibration for the {lens} lens yet.\n"
            f"Run:  python -m vision.calibrate --lens {lens}"
        )
    return cal


def phase_of(approach):
    return settings()["approach_phase"][approach]
