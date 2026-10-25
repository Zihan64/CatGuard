"""Benchmark the cat detector on the Pi and save the numbers for the report.

    python scripts/benchmark_detector.py                     # live camera, 300 frames
    python scripts/benchmark_detector.py --video cat.mp4     # recorded clip
    python scripts/benchmark_detector.py --threads 2 --frames 500

Prints latency (mean, p50, p95), detector throughput, how often a cat was found, and the
CPU temperature / throttling state before and after. Results go to data/benchmark.json.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from catguard.common import system  # noqa: E402
from catguard.perception.cat_detector import CatDetector  # noqa: E402
from catguard.sensing.camera import Camera  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--video")
p.add_argument("--frames", type=int, default=300)
p.add_argument("--threads", type=int, default=4)
p.add_argument("--threshold", type=float, default=0.5)
p.add_argument("--model", default="models/cat_detector.tflite")
p.add_argument("--labels", default="models/coco_labels.txt")
args = p.parse_args()

det = CatDetector(args.model, args.labels, threshold=args.threshold, threads=args.threads)
cam = Camera(source="video" if args.video else "picamera", video_path=args.video, fps=30)
cam.start()

before = system.status()
for _ in range(10):  # warm-up
    det.detect(cam.read()[0])

lat, scores, hits = [], [], 0
t0 = time.time()
for _ in range(args.frames):
    frame, _ = cam.read()
    d = det.detect(frame)
    lat.append(d.latency_ms)
    if d.cat_present:
        hits += 1
        scores.append(d.cat_score)
wall = time.time() - t0
after = system.status()
cam.stop()

result = {
    "model": os.path.basename(args.model),
    "threads": args.threads,
    "frames": args.frames,
    "source": args.video or "picamera",
    "latency_ms_mean": round(float(np.mean(lat)), 1),
    "latency_ms_p50": round(float(np.percentile(lat, 50)), 1),
    "latency_ms_p95": round(float(np.percentile(lat, 95)), 1),
    "detector_fps": round(1000 / float(np.mean(lat)), 1),
    "pipeline_fps": round(args.frames / wall, 1),
    "cat_found_pct": round(100 * hits / args.frames, 1),
    "cat_score_mean": round(float(np.mean(scores)), 2) if scores else None,
    "cpu_temp_before_c": before["cpu_temp_c"],
    "cpu_temp_after_c": after["cpu_temp_c"],
    "throttle_flags_after": after["throttle_flags"],
}
os.makedirs("data", exist_ok=True)
with open("data/benchmark.json", "w") as f:
    json.dump(result, f, indent=2)
for k, v in result.items():
    print(f"{k:22s} {v}")
print("saved data/benchmark.json")
