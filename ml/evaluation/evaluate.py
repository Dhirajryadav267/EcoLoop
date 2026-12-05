"""Measure a trained model on the held-out test split.

    python evaluation/evaluate.py --data datasets/ecoloop --model models/run1

Writes models/run1/evaluation.json. Only numbers from this report may be
quoted in documentation, always with the dataset version and test-set size.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from torch.utils.data import DataLoader
from torchvision import datasets, transforms

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "training"))
from train import MEAN, STD, build_model  # noqa: E402


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--threshold", type=float, default=0.6, help="confidence threshold used by the app")
    args = p.parse_args()

    ckpt = torch.load(args.model / "model.pt", map_location="cpu")
    classes = ckpt["classes"]
    model = build_model(ckpt["arch"], len(classes))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()

    tf = transforms.Compose([transforms.Resize(256), transforms.CenterCrop(224), transforms.ToTensor(), transforms.Normalize(MEAN, STD)])
    test = datasets.ImageFolder(args.data / "test", tf)
    if test.classes != classes:
        raise SystemExit("test/ class folders don't match the trained model's classes.")

    probs, labels = [], []
    with torch.no_grad():
        for x, y in DataLoader(test, batch_size=64):
            probs.append(torch.softmax(model(x), 1).numpy())
            labels.append(y.numpy())
    P, y = np.concatenate(probs), np.concatenate(labels)
    pred, conf = P.argmax(1), P.max(1)

    prec, rec, f1, support = precision_recall_fscore_support(y, pred, labels=range(len(classes)), zero_division=0)
    confident = conf >= args.threshold
    report = {
        "test_images": int(len(y)),
        "accuracy": round(float(accuracy_score(y, pred)), 4),
        "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
        "per_class": {c: {"precision": round(float(prec[i]), 4), "recall": round(float(rec[i]), 4),
                          "f1": round(float(f1[i]), 4), "support": int(support[i])} for i, c in enumerate(classes)},
        "confusion_matrix": {"labels": classes, "matrix": confusion_matrix(y, pred, labels=range(len(classes))).tolist()},
        "at_app_threshold": {
            "threshold": args.threshold,
            "share_auto_suggested": round(float(confident.mean()), 4),
            "accuracy_when_suggested": round(float((pred[confident] == y[confident]).mean()), 4) if confident.any() else None,
        },
        "calibration": {
            "mean_confidence": round(float(conf.mean()), 4),
            "accuracy": round(float((pred == y).mean()), 4),
            "note": "If mean confidence is far above accuracy, the model is over-confident; raise the app threshold.",
        },
    }
    out = args.model / "evaluation.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("test_images", "accuracy", "macro_f1", "at_app_threshold")}, indent=2))
    print(f"Full report: {out}")


if __name__ == "__main__":
    main()
