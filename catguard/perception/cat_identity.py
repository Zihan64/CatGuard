"""Which cat is it? A coat-colour match inside the detector's box.

The detector only says "cat". In a home with more than one cat, each sample also needs a name,
so that one cat's sleep is not logged as another's. The cats we tested with differ clearly in
coat (one is black and white, the other mostly dark), so three numbers are enough:

    dark    fraction of pixels darker than ``dark_below``
    white   fraction of bright pixels with little colour
    warm    fraction of saturated orange / brown pixels

They are measured on the middle of the box (the edges are mostly background) and compared with
one stored profile per cat. The nearest profile wins, unless nothing is close enough. The answer
is a majority vote over the last few detections, so one odd frame does not rename the cat.

Cameras differ. Node A's Camera Module 3 Wide has an infrared-cut filter; Node B's NoIR module
has none, so in daylight its picture has a pink cast and the same coat gives different numbers.
Two ways to deal with that, and they can be combined:

- ``white_balance: true`` applies a grey-world correction before measuring: each colour channel
  is scaled so the whole frame averages to grey, which removes most of a global cast.
- give each node its own profiles, measured with that node's camera
  (``python -m catguard.perception.cat_identity IMAGE x y w h`` prints the three numbers).

The profiles live in the node's config:

    identity:
      enabled: true
      white_balance: false
      cats:
        - {name: Captain, dark: 0.45, white: 0.35, warm: 0.02}
        - {name: Kiwi,    dark: 0.70, white: 0.05, warm: 0.05}
"""
import logging
from collections import Counter, deque

import cv2
import numpy as np

log = logging.getLogger("catguard.identity")

FEATURES = ("dark", "white", "warm")


def grey_world(frame_bgr: np.ndarray) -> np.ndarray:
    """Scale each channel so the frame's mean is neutral grey. Removes a global colour cast."""
    means = frame_bgr[::8, ::8].reshape(-1, 3).mean(axis=0)
    gains = means.mean() / np.maximum(means, 1e-6)
    return np.clip(frame_bgr.astype(np.float32) * gains, 0, 255).astype(np.uint8)


def coat_features(frame_bgr: np.ndarray, box, white_balance: bool = False, dark_below: int = 70,
                  white_above: int = 170, margin: float = 0.2) -> dict | None:
    """The three coat fractions for the middle of ``box`` (x, y, w, h), or None if it is too small."""
    x, y, w, h = box
    H, W = frame_bgr.shape[:2]
    x0, y0 = max(0, int(x + w * margin)), max(0, int(y + h * margin))
    x1, y1 = min(W, int(x + w * (1 - margin))), min(H, int(y + h * (1 - margin)))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    src = grey_world(frame_bgr) if white_balance else frame_bgr
    hsv = cv2.cvtColor(cv2.resize(src[y0:y1, x0:x1], (48, 48)), cv2.COLOR_BGR2HSV)
    hue, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    dark = val < dark_below
    white = (val > white_above) & (sat < 50)
    warm = (hue >= 5) & (hue <= 25) & (sat > 70) & ~dark
    return {"dark": round(float(dark.mean()), 3), "white": round(float(white.mean()), 3),
            "warm": round(float(warm.mean()), 3)}


class CatIdentifier:
    def __init__(self, cats: list[dict], white_balance: bool = False, max_distance: float = 0.35,
                 history: int = 15):
        self.cats = [c for c in cats if c.get("name")]
        self.white_balance = white_balance
        self.max_distance = max_distance      # summed absolute difference over the three fractions
        self._votes: deque = deque(maxlen=history)
        self.last_features: dict | None = None
        log.info("Cat identity: %d profile(s)%s", len(self.cats), ", grey-world white balance" if white_balance else "")

    def reset(self) -> None:
        """The cat left the frame: the next one starts with a clean vote."""
        self._votes.clear()
        self.last_features = None

    def match(self, features: dict) -> str | None:
        best, best_d = None, self.max_distance
        for cat in self.cats:
            d = sum(abs(features[k] - float(cat.get(k, 0.0))) for k in FEATURES)
            if d <= best_d:
                best, best_d = cat["name"], d
        return best

    def update(self, frame_bgr: np.ndarray, box) -> str | None:
        """Feed one detection. Returns the name that most recent detections agree on, or None."""
        if box is None:
            return self.name
        features = coat_features(frame_bgr, box, self.white_balance)
        if features is None:
            return self.name
        self.last_features = features
        self._votes.append(self.match(features))
        return self.name

    @property
    def name(self) -> str | None:
        named = [v for v in self._votes if v]
        if not named or len(named) * 2 < len(self._votes):   # most detections matched nobody
            return None
        return Counter(named).most_common(1)[0][0]


if __name__ == "__main__":   # print a profile: python -m catguard.perception.cat_identity IMAGE x y w h [--wb]
    import sys
    args = [a for a in sys.argv[1:] if a != "--wb"]
    image = cv2.imread(args[0])
    if image is None:
        raise SystemExit(f"cannot read {args[0]}")
    region = tuple(int(v) for v in args[1:5]) if len(args) >= 5 else (0, 0, image.shape[1], image.shape[0])
    print(coat_features(image, region, white_balance="--wb" in sys.argv, margin=0.2 if len(args) >= 5 else 0.0))
