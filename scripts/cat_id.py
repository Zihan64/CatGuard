"""Tell the two cats apart by coat colour: Captain 船长 (black & white) vs Kiwi 猫咪 (狸花 tabby).

    .venv/bin/python scripts/cat_id.py data/live/snaps/2026-11-25          # label every snapshot under a dir
    .venv/bin/python scripts/cat_id.py some.jpg --show                      # one image, print features

The detector only says "cat", so on each snapshot we re-detect the cat box, take the inner part
of it (less background), and measure the coat in HSV:
  dark   V < 70                       (black fur)
  white  V > 165 and S < 50           (white fur)
  warm   hue 5-22 (orange/brown; yellow walls/wood excluded), S >= 45, 60 <= V <= 210   (tabby brown)
  mid    everything else              (tabby grey/brown mid-tones, stripes)
A tuxedo is mostly dark+white with little in between; a tabby is mostly mid-tones and/or warm.
On IR / greyscale frames (frame saturation ~0) only the dark/white vs mid split is used.

THRESHOLDS ARE A FIRST GUESS (no Kiwi images yet). Every snapshot's features go to
<day>_snaps.csv, so they can be re-tuned and the whole day re-labelled with this script.
"""
import argparse
import csv
import sys
from pathlib import Path

import cv2
import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CAPTAIN, KIWI, UNKNOWN = "Captain 船长", "Kiwi 猫咪", "unknown"
FEATURES = ["dark", "white", "warm", "mid", "gray_frame", "box_frac"]
SNAP_COLS = ["time_local", "ts", "node", "snap", "label", "conf", "cat_score"] + FEATURES

_detector = None


def detector():
    global _detector
    if _detector is None:
        from catguard.perception.cat_detector import CatDetector
        _detector = CatDetector(model_path=str(REPO / "models/cat_detector.tflite"),
                                labels_path=str(REPO / "models/coco_labels.txt"),
                                threshold=0.35, person_threshold=0.9, threads=1)
    return _detector


def features(img, box) -> dict:
    H, W = img.shape[:2]
    x, y, w, h = box
    # inner 70% of the box: the cat's body, fewer background pixels and no box outline
    x0, y0 = max(0, int(x + 0.15 * w)), max(0, int(y + 0.15 * h))
    x1, y1 = min(W, int(x + 0.85 * w)), min(H, int(y + 0.85 * h))
    crop = img[y0:y1, x0:x1]
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).reshape(-1, 3).astype(np.int16)
    hue, s, v = hsv[:, 0], hsv[:, 1], hsv[:, 2]
    dark = v < 70
    white = (v > 165) & (s < 50)
    warm = (hue >= 5) & (hue <= 22) & (s >= 45) & (v >= 60) & (v <= 210) & ~dark & ~white
    n = max(1, len(v))
    frame_s = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)[:, :, 1].mean()
    return {"dark": dark.sum() / n, "white": white.sum() / n, "warm": warm.sum() / n,
            "mid": 1 - (dark | white).sum() / n, "gray_frame": int(frame_s < 12),
            "box_frac": (w * h) / float(W * H)}


def decide(f: dict) -> tuple[str, float]:
    tux = f["dark"] + f["white"]
    if f["box_frac"] < 0.004:                       # cat too small to judge
        return UNKNOWN, 0.0
    if not f["gray_frame"] and f["warm"] >= 0.20:
        return KIWI, min(1.0, f["warm"] / 0.35)
    if tux >= 0.60 and f["dark"] >= 0.15:           # big black + white areas, few mid-tones
        return CAPTAIN, min(1.0, (tux - 0.45) / 0.35)
    if f["mid"] >= 0.60:
        return KIWI, min(1.0, (f["mid"] - 0.45) / 0.35)
    return UNKNOWN, 0.0


def classify(img) -> dict:
    """Detect the cat in a BGR frame and label it. Returns label, conf, cat_score and features."""
    det = detector().detect(img)
    if det.cat_box is None:
        return {"label": UNKNOWN, "conf": 0.0, "cat_score": 0.0}
    f = features(img, det.cat_box)
    label, conf = decide(f)
    return {"label": label, "conf": round(conf, 2), "cat_score": round(float(det.cat_score), 2),
            **{k: round(float(v), 3) for k, v in f.items()}}


def classify_file(path) -> dict:
    img = cv2.imread(str(path))
    if img is None:
        return {"label": UNKNOWN, "conf": 0.0, "cat_score": 0.0}
    return classify(img)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("paths", nargs="+", help="jpg files or directories (searched recursively)")
    p.add_argument("--show", action="store_true", help="print features per image")
    a = p.parse_args()
    files = []
    for s in a.paths:
        q = Path(s)
        files += sorted(q.rglob("*.jpg")) if q.is_dir() else [q]
    counts = {}
    for fp in files:
        r = classify_file(fp)
        counts[r["label"]] = counts.get(r["label"], 0) + 1
        if a.show or len(files) <= 50:
            print(fp, r)
    print("totals:", counts)


if __name__ == "__main__":
    main()
