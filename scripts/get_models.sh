#!/usr/bin/env bash
# Download the COCO-pretrained SSD MobileNet v1 (quantized) TFLite detector.
# Saves models/cat_detector.tflite and models/coco_labels.txt.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
URL="https://storage.googleapis.com/download.tensorflow.org/models/tflite/coco_ssd_mobilenet_v1_1.0_quant_2018_06_29.zip"
TMP="$(mktemp -d)"
curl -fL -o "$TMP/ssd.zip" "$URL"
unzip -o -q "$TMP/ssd.zip" -d "$TMP"
mv "$TMP/detect.tflite" models/cat_detector.tflite
mv "$TMP/labelmap.txt" models/coco_labels.txt
rm -rf "$TMP"
echo "Saved models/cat_detector.tflite and models/coco_labels.txt"
