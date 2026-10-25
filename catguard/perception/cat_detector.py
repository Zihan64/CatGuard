"""Find the cat (and any people) in a frame with a COCO-pretrained TFLite detector.

Model: SSD MobileNet v1 (quantized, 300x300), the standard TFLite COCO detector.
Get it with ``scripts/get_models.sh`` (saved as models/cat_detector.tflite + models/coco_labels.txt).
COCO already includes ``cat`` and ``person``, so no training is needed for this stage. People
counts feed the context check (visitors in the room), which is why we dropped the PIR sensor.

Runs on the Pi's CPU with ai-edge-litert (or tflite-runtime / TensorFlow as fallbacks).
"""
import importlib
import logging
import math
import time
from dataclasses import dataclass, field

import cv2
import numpy as np

log = logging.getLogger("catguard.detector")


@dataclass
class Detections:
    cat_box: tuple[int, int, int, int] | None = None   # x, y, w, h in pixels
    cat_score: float = 0.0
    people: list[tuple[int, int, int, int]] = field(default_factory=list)
    latency_ms: float = 0.0

    @property
    def cat_present(self) -> bool:
        return self.cat_box is not None


def _load_interpreter(model_path: str, threads: int):
    for module in ("ai_edge_litert.interpreter", "tflite_runtime.interpreter"):
        try:
            return importlib.import_module(module).Interpreter(model_path=model_path, num_threads=threads)
        except ImportError:
            continue
    try:
        import tensorflow as tf
        return tf.lite.Interpreter(model_path=model_path, num_threads=threads)
    except ImportError as exc:
        raise ImportError("No TFLite runtime found. pip install ai-edge-litert (or tflite-runtime).") from exc


class CatDetector:
    def __init__(self, model_path: str = "models/cat_detector.tflite",
                 labels_path: str = "models/coco_labels.txt",
                 threshold: float = 0.5, person_threshold: float = 0.6, threads: int = 4):
        self.threshold = threshold
        self.person_threshold = person_threshold
        self.interp = _load_interpreter(model_path, threads)
        self.interp.allocate_tensors()

        inp = self.interp.get_input_details()[0]
        self._input_index = inp["index"]
        self._in_h, self._in_w = int(inp["shape"][1]), int(inp["shape"][2])
        self._float_input = inp["dtype"] == np.float32

        # TFLite_Detection_PostProcess outputs: boxes, classes, scores, count (":1", ":2", ":3").
        outs = sorted(self.interp.get_output_details(), key=lambda d: d["name"])
        self._out = [d["index"] for d in outs]

        with open(labels_path) as f:
            labels = [line.strip() for line in f if line.strip()]
        if labels and labels[0] == "???":
            labels = labels[1:]
        self.labels = labels
        log.info("Detector loaded: %s (%dx%d, %s input)", model_path, self._in_w, self._in_h,
                 "float" if self._float_input else "uint8")

    def detect(self, frame_bgr: np.ndarray) -> Detections:
        h, w = frame_bgr.shape[:2]
        img = cv2.resize(cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB), (self._in_w, self._in_h))
        if self._float_input:
            img = (img.astype(np.float32) - 127.5) / 127.5
        self.interp.set_tensor(self._input_index, np.expand_dims(img, 0))

        t0 = time.perf_counter()
        self.interp.invoke()
        latency_ms = (time.perf_counter() - t0) * 1000

        boxes = self.interp.get_tensor(self._out[0])[0]
        classes = self.interp.get_tensor(self._out[1])[0]
        scores = self.interp.get_tensor(self._out[2])[0]
        count = int(self.interp.get_tensor(self._out[3])[0])

        result = Detections(latency_ms=latency_ms)
        for i in range(count):
            label = self._label(classes[i])
            score = float(scores[i])
            ymin, xmin, ymax, xmax = boxes[i]
            box = (int(xmin * w), int(ymin * h), int((xmax - xmin) * w), int((ymax - ymin) * h))
            if label == "cat" and score >= self.threshold and score > result.cat_score:
                result.cat_box, result.cat_score = box, score
            elif label == "person" and score >= self.person_threshold:
                result.people.append(box)
        return result

    def _label(self, class_id) -> str:
        i = int(class_id)
        return self.labels[i] if 0 <= i < len(self.labels) else str(i)


class MockDetector:
    """Stand-in for laptop runs without a model: a cat that comes and goes."""

    def __init__(self, width: int = 1280, height: int = 720):
        self.width, self.height = width, height
        self._t0 = time.time()

    def detect(self, frame_bgr: np.ndarray) -> Detections:
        t = time.time() - self._t0
        if (t % 50) > 40:  # absent 10 s out of every 50
            return Detections(latency_ms=1.0)
        cx = int(self.width * (0.5 + 0.15 * math.sin(t / 6)))
        cy = int(self.height * 0.6)
        return Detections(cat_box=(cx - 170, cy - 100, 340, 200), cat_score=0.87, latency_ms=1.0)
