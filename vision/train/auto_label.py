"""Step 2 of training: draw the boxes automatically, then check them by eye.

Because the board is plain white and the camera doesn't move, comparing each
photo to the empty-board photo finds the cars. This writes YOLO label files
so we don't have to draw 1000+ boxes by hand.

Run:  python -m vision.train.auto_label --lens flow

Then open vision/train/dataset/preview/ and look at every picture.
If a box is wrong (two cars in one box, a shadow boxed, a car missed),
delete that picture from preview/ and run:
      python -m vision.train.auto_label --lens flow --keep-only-previewed
which drops those photos from the dataset.
"""

import argparse
import random
import shutil

import cv2

from common.config import ROOT, settings
from vision.detector import BackgroundTracker, background_path_for

TRAIN_DIR = ROOT / "vision" / "train"
RAW_DIR = TRAIN_DIR / "raw"
DATASET = TRAIN_DIR / "dataset"


def write_data_yaml():
    text = (
        f"path: {DATASET}\n"
        "train: images/train\n"
        "val: images/val\n"
        "names:\n"
        "  0: car\n"
    )
    (DATASET / "data.yaml").write_text(text)


def label_all(lens, val_share=0.2, seed=0):
    bg_path = background_path_for(lens)
    if not bg_path.exists():
        raise SystemExit(f"No empty-board photo ({bg_path.name}). Run vision.calibrate first.")
    b = settings()["bgsub"]
    finder = BackgroundTracker(bg_path, diff_threshold=b["diff_threshold"],
                               min_area_px=b["min_area_px"], max_area_px=b["max_area_px"])

    photos = sorted(RAW_DIR.glob(f"{lens}_*.jpg"))
    if not photos:
        raise SystemExit("No photos in vision/train/raw. Run vision.train.capture first.")

    if DATASET.exists():
        shutil.rmtree(DATASET)
    for split in ("train", "val"):
        (DATASET / "images" / split).mkdir(parents=True)
        (DATASET / "labels" / split).mkdir(parents=True)
    (DATASET / "preview").mkdir(parents=True)

    random.Random(seed).shuffle(photos)
    n_val = max(1, int(len(photos) * val_share))
    total_boxes = 0
    for i, photo in enumerate(photos):
        split = "val" if i < n_val else "train"
        img = cv2.imread(str(photo))
        h, w = img.shape[:2]
        boxes = finder.find_boxes(img)
        total_boxes += len(boxes)

        lines = []
        preview = img.copy()
        for x1, y1, x2, y2 in boxes:
            # YOLO format: class x_centre y_centre width height, all 0-1
            lines.append(f"0 {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} "
                         f"{(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
            cv2.rectangle(preview, (int(x1), int(y1)), (int(x2), int(y2)), (0, 0, 255), 2)
        cv2.putText(preview, f"{len(boxes)} cars", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)

        shutil.copy(photo, DATASET / "images" / split / photo.name)
        (DATASET / "labels" / split / f"{photo.stem}.txt").write_text("\n".join(lines))
        cv2.imwrite(str(DATASET / "preview" / photo.name), preview)

    write_data_yaml()
    print(f"Labelled {len(photos)} photos, {total_boxes} cars in total.")
    print(f"Now check every picture in {DATASET / 'preview'} and delete the bad ones,")
    print(f"then run:  python -m vision.train.auto_label --lens {lens} --keep-only-previewed")


def keep_only_previewed():
    kept = {p.name for p in (DATASET / "preview").glob("*.jpg")}
    removed = 0
    for split in ("train", "val"):
        for img in (DATASET / "images" / split).glob("*.jpg"):
            if img.name not in kept:
                img.unlink()
                (DATASET / "labels" / split / f"{img.stem}.txt").unlink(missing_ok=True)
                removed += 1
    print(f"Removed {removed} photos you deleted from preview/. {len(kept)} left.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lens", choices=["flow", "enforcement"], default="flow")
    parser.add_argument("--keep-only-previewed", action="store_true")
    args = parser.parse_args()
    if args.keep_only_previewed:
        keep_only_previewed()
    else:
        label_all(args.lens)


if __name__ == "__main__":
    main()
