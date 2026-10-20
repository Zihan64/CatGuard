"""Find the cat in a frame and return its box plus a torso region.

Plan: a COCO-pretrained detector (``cat`` class) exported to TFLite, run every N frames.
The torso region is the lower-central part of the box, used by the breathing estimator.
Model file: models/cat_detector.tflite (not committed; see training/README.md).
"""


class CatDetector:
    def __init__(self, model_path: str = "models/cat_detector.tflite", threshold: float = 0.5):
        self.model_path = model_path
        self.threshold = threshold

    def detect(self, frame) -> dict | None:
        """Return {"box": (x, y, w, h), "torso": (x, y, w, h), "score": float} or None."""
        raise NotImplementedError
