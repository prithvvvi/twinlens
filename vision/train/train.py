"""Step 3 of training: fine-tune YOLO26n on our labelled toy-car photos.

Run:  python -m vision.train.train
      python -m vision.train.train --epochs 40     (quicker, a bit less accurate)

When it finishes it copies the best model to models/toycars.pt. Then in
config/settings.yaml set:
    weights: models/toycars.pt
    classes: null
"""

import argparse
import shutil

from common.config import ROOT
from vision.detector import pick_device

DATA = ROOT / "vision" / "train" / "dataset" / "data.yaml"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=8)
    args = parser.parse_args()

    if not DATA.exists():
        raise SystemExit("No dataset yet. Run vision.train.capture, then vision.train.auto_label.")

    from ultralytics import YOLO

    device = pick_device("auto")
    print(f"Training on {device}. This can take a while; leave the laptop plugged in.")
    model = YOLO(str(ROOT / "models" / "yolo26n.pt"))
    model.train(
        data=str(DATA),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        project=str(ROOT / "vision" / "train" / "runs"),
        name="toycars",
        exist_ok=True,
        patience=20,      # stop early if it stops improving
    )
    best = ROOT / "vision" / "train" / "runs" / "toycars" / "weights" / "best.pt"
    if best.exists():
        shutil.copy(best, ROOT / "models" / "toycars.pt")
        print("Saved models/toycars.pt")
        print("Now set  weights: models/toycars.pt  and  classes: null  in config/settings.yaml")
    else:
        print(f"Training finished but {best} wasn't found. Check the output above.")


if __name__ == "__main__":
    main()
