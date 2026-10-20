"""Classify the cat's state over a short window: rest / active / grooming / twitching.

Plan: features from the detector box over ~5 s (box motion, size change, optical-flow energy
inside the box) -> a small classifier trained on our own labeled clips (training/).
Only ``rest`` windows feed the breathing estimator and count toward sleep bouts.
"""

STATES = ("rest", "active", "grooming", "twitching")


class RestClassifier:
    def __init__(self, model_path: str = "models/rest_classifier.tflite"):
        self.model_path = model_path

    def update(self, box, frame) -> None:
        """Push the latest box/frame into the feature window."""
        raise NotImplementedError

    def state(self) -> tuple[str, float]:
        """Current (state, confidence)."""
        raise NotImplementedError
