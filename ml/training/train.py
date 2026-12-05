"""Transfer-learn an e-waste classifier on an ImageFolder dataset.

    python training/train.py --data datasets/ecoloop --arch mobilenet_v3_small --epochs 15 --out models/run1

Uses ImageNet-pretrained weights from torchvision, replaces the classifier
head, trains with light augmentation, and keeps the checkpoint with the best
validation accuracy. The test split is never touched here.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


def build_model(arch: str, num_classes: int) -> nn.Module:
    if arch == "mobilenet_v3_small":
        m = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.IMAGENET1K_V1)
        m.classifier[3] = nn.Linear(m.classifier[3].in_features, num_classes)
    elif arch == "resnet18":
        m = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
        m.fc = nn.Linear(m.fc.in_features, num_classes)
    else:
        raise SystemExit(f"Unknown architecture: {arch}")
    return m


def loaders(root: Path, batch: int, workers: int) -> tuple[DataLoader, DataLoader, list[str]]:
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.6, 1.0)),
        transforms.RandomHorizontalFlip(),
        transforms.ColorJitter(0.2, 0.2, 0.2),
        transforms.ToTensor(),
        transforms.Normalize(MEAN, STD),
    ])
    eval_tf = transforms.Compose([transforms.Resize(256), transforms.CenterCrop(224), transforms.ToTensor(), transforms.Normalize(MEAN, STD)])
    train = datasets.ImageFolder(root / "train", train_tf)
    val = datasets.ImageFolder(root / "val", eval_tf)
    if train.classes != val.classes:
        raise SystemExit("train/ and val/ must contain the same class folders.")
    return (DataLoader(train, batch, shuffle=True, num_workers=workers),
            DataLoader(val, batch, shuffle=False, num_workers=workers), train.classes)


def evaluate(model: nn.Module, loader: DataLoader, device: str) -> float:
    model.eval()
    correct = total = 0
    with torch.no_grad():
        for x, y in loader:
            pred = model(x.to(device)).argmax(1).cpu()
            correct += int((pred == y).sum())
            total += len(y)
    return correct / max(total, 1)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--arch", default="mobilenet_v3_small", choices=["mobilenet_v3_small", "resnet18"])
    p.add_argument("--epochs", type=int, default=15)
    p.add_argument("--batch", type=int, default=32)
    p.add_argument("--lr", type=float, default=1e-3)
    p.add_argument("--workers", type=int, default=2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    torch.manual_seed(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    train_dl, val_dl, classes = loaders(args.data, args.batch, args.workers)
    model = build_model(args.arch, len(classes)).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs)
    loss_fn = nn.CrossEntropyLoss(label_smoothing=0.05)

    args.out.mkdir(parents=True, exist_ok=True)
    log, best = [], -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        started, running, seen = time.time(), 0.0, 0
        for x, y in train_dl:
            x, y = x.to(device), y.to(device)
            opt.zero_grad()
            loss = loss_fn(model(x), y)
            loss.backward()
            opt.step()
            running += float(loss) * len(y)
            seen += len(y)
        sched.step()
        val_acc = evaluate(model, val_dl, device)
        log.append({"epoch": epoch, "train_loss": round(running / max(seen, 1), 4), "val_accuracy": round(val_acc, 4),
                    "seconds": round(time.time() - started, 1)})
        print(log[-1])
        if val_acc > best:
            best = val_acc
            torch.save({"arch": args.arch, "state_dict": model.state_dict(), "classes": classes}, args.out / "model.pt")

    (args.out / "labels.json").write_text(json.dumps(classes, indent=2))
    (args.out / "train_log.json").write_text(json.dumps({"args": {k: str(v) for k, v in vars(args).items()}, "epochs": log,
                                                          "best_val_accuracy": round(best, 4)}, indent=2))
    print(f"Best validation accuracy {best:.4f}. Now run evaluation/evaluate.py on the held-out test split.")


if __name__ == "__main__":
    main()
