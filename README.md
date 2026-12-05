# TwinLens

One intersection, two cameras, two separate jobs:

- **Lens 1 (enforcement)** flags toy cars that run the red light. Its photos stay on the laptop.
- **Lens 2 (flow)** counts the cars queued on each road. It sends only numbers.
- The **controller** turns those numbers into timing requests for the **Arduino Uno**, which runs the lights and enforces every safety rule (no conflicting greens, min/max green, yellow, all-red, fallback if the laptop goes quiet).
- The **dashboard** shows it all live, plus modelled idling, fuel and CO2.

This is a miniature demo with toy cars. It is not built to connect to real traffic signals, and it should never film real roads.

The full step-by-step build guide (wiring, phones, calibration, training, demo script) is in our TwinLens Build Guide doc.

## Quick start (Mac)

```bash
cd twinlens
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd models && python -c "from ultralytics import YOLO; YOLO('yolo26n.pt')" && cd ..
cd dashboard && npm install && npm run build && cd ..
pytest                              # everything should pass
scripts/start_all.sh sim-only       # try it all with no hardware
```

Then upload `arduino/twinlens_controller/twinlens_controller.ino` with the Arduino IDE, calibrate both lenses, and run `scripts/start_all.sh live`.

## Programs

| Command | What it does |
| --- | --- |
| `python -m hub.server` | The hub. Dashboard at http://127.0.0.1:8000 |
| `python -m controller.controller` | Optimizer + serial link to the Uno (`--fixed`, `--no-arduino`) |
| `python -m flow.queue_service` | Lens 2 (`--source file.mp4`, `--record`) |
| `python -m enforcement.enforcement_service` | Lens 1 (`--source file.mp4`, `--record`) |
| `python -m sim.simulator` | Fake traffic instead of Lens 2 |
| `python -m sim.compare` | Fixed-time vs TwinLens on the same simulated traffic |
| `python -m vision.list_cameras` | Which camera is which |
| `python -m vision.calibrate --lens flow` | Mark lanes, stop lines and scale |
| `python -m vision.try_detector` | Check the detector sees the cars |
| `python -m vision.train.capture` / `auto_label` / `train` | Fine-tune YOLO on our cars |

## Credits and licences

- Car detection uses [Ultralytics YOLO](https://docs.ultralytics.com/), which is licensed AGPL-3.0. If we publish this code, that licence applies to it, so share it openly (for example a public GitHub repo).
- Idling and CO2 factors: Natural Resources Canada.
