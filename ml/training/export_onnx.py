"""Export a trained checkpoint to ONNX for lightweight serving.

    python training/export_onnx.py --model models/run1
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from train import build_model


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--model", type=Path, required=True)
    args = p.parse_args()
    ckpt = torch.load(args.model / "model.pt", map_location="cpu")
    model = build_model(ckpt["arch"], len(ckpt["classes"]))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    out = args.model / "model.onnx"
    torch.onnx.export(model, torch.randn(1, 3, 224, 224), str(out), input_names=["image"], output_names=["logits"],
                      dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}}, opset_version=17)
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
