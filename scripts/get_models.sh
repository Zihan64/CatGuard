#!/usr/bin/env bash
# Download the COCO-pretrained SSD MobileNet v1 (quantized) TFLite detector.
# Saves models/cat_detector.tflite and models/coco_labels.txt.
# Tries the TensorFlow release zip first, then the same model from google-coral/test_data.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p models
URL="https://storage.googleapis.com/download.tensorflow.org/models/tflite/coco_ssd_mobilenet_v1_1.0_quant_2018_06_29.zip"
CORAL="https://raw.githubusercontent.com/google-coral/test_data/master"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
if curl -fsSL -o "$TMP/ssd.zip" "$URL" && unzip -o -q "$TMP/ssd.zip" -d "$TMP"; then
  mv "$TMP/detect.tflite" models/cat_detector.tflite
  mv "$TMP/labelmap.txt" models/coco_labels.txt
else
  echo "TensorFlow download failed; using the google-coral copy"
  curl -fsSL -o models/cat_detector.tflite "$CORAL/ssd_mobilenet_v1_coco_quant_postprocess.tflite"
  curl -fsSL -o models/coco_labels.txt "$CORAL/coco_labels.txt"
fi
echo "Saved models/cat_detector.tflite and models/coco_labels.txt"
