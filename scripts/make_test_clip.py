"""Make simulated camera clips for testing without a camera.

    python scripts/make_test_clip.py            # writes clips/test_a.mp4 and clips/test_b.mp4

Each clip shows an empty bed, then a cat (a public test photo from google-coral/test_data)
slides in and rests with a slight "breathing" motion. The frames are labeled as simulated.
Use them with --video, e.g. `python -m nodes.node_a --video clips/test_a.mp4` or
`python scripts/benchmark_detector.py --video clips/test_a.mp4`.
"""
import os
import urllib.request

import cv2
import numpy as np

CAT_URL = "https://raw.githubusercontent.com/google-coral/test_data/master/cat.bmp"
W, H, FPS = 1280, 720, 15


def load_cat(path="clips/cat.bmp"):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        urllib.request.urlretrieve(CAT_URL, path)
    img = cv2.imread(path)
    return cv2.resize(img, (int(img.shape[1] * 1.25), int(img.shape[0] * 1.25)))


def background():
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 1, (H // 8, W // 8)).astype(np.float32)
    noise = cv2.resize(cv2.GaussianBlur(noise, (0, 0), 2), (W, H))
    base = np.dstack([70 + 18 * noise, 62 + 15 * noise, 52 + 12 * noise]).clip(0, 255).astype(np.uint8)
    cv2.ellipse(base, (W // 2, H // 2 + 40), (430, 230), 0, 0, 360, (95, 88, 80), -1)
    return cv2.GaussianBlur(base, (0, 0), 3)


def make(out, cat, t_in, t_rest, total=60.0, side="right"):
    base = background()
    ch, cw = cat.shape[:2]
    cx_final, cy = (W - cw) // 2, (H - ch) // 2 + 30
    vw = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for i in range(int(total * FPS)):
        t = i / FPS
        f = base.copy()
        if t >= t_in:
            if t < t_rest:
                k = 1 - (1 - (t - t_in) / (t_rest - t_in)) ** 2
                start = W if side == "right" else -cw
                x, s = int(start + (cx_final - start) * k), 1.0
            else:
                x, s = cx_final, 1.0 + 0.012 * np.sin(2 * np.pi * 0.4 * (t - t_rest))
            c = cv2.resize(cat, (int(cw * s), int(ch * s)))
            hh, ww = c.shape[:2]
            y, x2 = cy - (hh - ch) // 2, x - (ww - cw) // 2
            x0, x1 = max(x2, 0), min(x2 + ww, W)
            if x1 > x0:
                f[y:y + hh, x0:x1] = c[:, x0 - x2:x1 - x2]
        cv2.putText(f, "SIMULATED CAMERA INPUT (test image)", (W - 560, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
        vw.write(f)
    vw.release()
    print("wrote", out)


if __name__ == "__main__":
    os.makedirs("clips", exist_ok=True)
    cat = load_cat()
    make("clips/test_a.mp4", cat, t_in=6, t_rest=11, side="right")
    make("clips/test_b.mp4", cat, t_in=24, t_rest=28, side="left")
