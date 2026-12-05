# EcoLoop e-waste image classifier (offline training)

This folder trains a **local** image classifier (MobileNetV3-Small or ResNet18 with transfer learning) that can later replace or back up the hosted NVIDIA vision model used in production.

**Status: not trained.** No dataset has been downloaded and no model or accuracy figure exists. The production app uses the hosted vision model, with manual selection as the fallback (see [docs/ai-models.md](../docs/ai-models.md)). Until this pipeline has been run and its evaluation report reviewed, the app must not describe a local model as available or accurate.

Training runs offline on a machine with Python 3.11+ (a GPU helps but isn't required), **not** on Vercel. PyTorch is far beyond Vercel's 250 MB function limit, which is why these dependencies live in `ml/requirements.txt` and not the app's `requirements.txt`.

## 1. Choose a dataset and check its license

| Candidate | Size | Classes | License status |
|---|---|---|---|
| [E-Tadweer Image Dataset v2 (ETID-v2)](https://data.mendeley.com/datasets/bndsgcspbx/2), Mendeley Data | 14,055 RGB images | 23 | **Check before use.** It aggregates several source datasets, and its README lists each source's license. Use only sources whose licenses allow your use, keep attribution, and record them below. |
| [E-Tadweer Image Dataset v1 (ETID)](https://data.mendeley.com/datasets/bndsgcspbx) | 6,269 | 7 (keyboard, laptop, mobile, mouse, battery, cable, PCB) | Same check as above. |
| Roboflow Universe e-waste projects (e.g. [E-Waste-Datasets-10K](https://universe.roboflow.com/dio-roboflow-workspace/e-waste-datasets-10k)) | varies | varies | Licenses vary per project (some CC BY 4.0, some unspecified). Object-detection sets need cropping to classification images. |

Before training, record the dataset name and version, its URL, the license of every image source used, the attribution required, and the date checked in `ml/datasets/LICENSES.md`. Don't commit images to this repository (`ml/datasets/raw/` is git-ignored).

## 2. Arrange images by EcoLoop category

Training expects `ImageFolder` layout, one folder per **EcoLoop category slug**:

```
ml/datasets/ecoloop/
  train/  laptops/  mobile_phones/  tablets/  keyboards/  mice/  chargers_adapters/  batteries/  circuit_boards/ ...
  val/    (same folders)
  test/   (same folders; never used for training or model selection)
```

Map source classes to slugs in `ml/datasets/label_map.json` (example: `{"mobile": "mobile_phones", "cable": "chargers_adapters", "pcb": "circuit_boards"}`). Classes with no clear mapping are left out rather than forced into `other_components`.

Split by **source photo or device**, not at random per image, so near-duplicates don't leak from training into testing.

## 3. Train

```bash
cd ml
python -m venv .venv && .venv/bin/pip install -r requirements.txt   # Windows: .venv\Scripts\pip
python training/train.py --data datasets/ecoloop --arch mobilenet_v3_small --epochs 15 --out models/run1
```

The run writes `models/run1/model.pt`, `labels.json` and `train_log.json` (loss and validation accuracy per epoch).

## 4. Evaluate on the held-out test split

```bash
python evaluation/evaluate.py --data datasets/ecoloop --model models/run1
```

This writes `models/run1/evaluation.json`: overall accuracy, macro F1, per-class precision, recall and support, the confusion matrix, and a calibration summary. **Only figures from this file may appear in documentation**, together with the dataset version and test-set size.

## 5. Export for serving

```bash
python training/export_onnx.py --model models/run1
```

This writes `models/run1/model.onnx`, a few MB for MobileNetV3-Small. Serving it would mean adding a `local` provider in `backend/app/ml/classifier.py` with `onnxruntime`. Check the function size limit first, or run it as a separate small service.

## Ground rules
- No accuracy claim without an `evaluation.json` from a held-out test set.
- The app always asks the user to confirm the category; a local model changes nothing about that.
- No hazardous-material or disposal-safety decisions from photos.
