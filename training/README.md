# Training (off-device)

Models are trained on a laptop or Colab and exported to TFLite for the Pi. Nothing here runs
on the nodes. Model files are not committed; they will be attached to the release.

| Model | Data | Output |
| --- | --- | --- |
| Cat detector | COCO-pretrained, fine-tuned on our clips if needed | `models/cat_detector.tflite` |
| Rest classifier | Our labeled 5 s windows: rest / active / grooming / twitching | `models/rest_classifier.tflite` |

Workflow:
1. Nodes save 30 s rest clips to `data/clips/` (local only, never committed).
2. `label_clips.py` steps through clips and records a label per 5 s window.
3. `train_rest_classifier.py` extracts box-motion and flow features and trains a small classifier.
4. Breathing accuracy study: count breaths by eye on 60 s clips and compare with the estimator.

Ground truth for the accuracy study comes from manual counts on replayed clips, the same
method vets ask owners to use at home.
