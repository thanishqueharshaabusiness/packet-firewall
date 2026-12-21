"""Train the page sorter on a GPU (Colab or Kaggle) and export it to ONNX.

One EfficientNet-B0 (timm, ImageNet weights) with three heads: document type, "first page of
its document", and quarter-turn rotation. Pages are prepared with the library's own
preprocess(), so training and inference see identical inputs.

    python evals/training/train_sorter.py --data data/generated --out models/page_sorter

Outputs in --out: page_sorter.onnx, page_sorter.json (labels, input size, metrics) and
page_sorter_metrics.json (the report card, also copied to evals/results/page_sorter.json).
--smoke runs a tiny CPU check of the whole script in about a minute.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

from packet_verifier.page_sorter import DOC_TYPES, ROTATIONS, decode, preprocess, split_bundle

TURN = {
    90: Image.Transpose.ROTATE_90,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_270,
}


def load_items(root: Path, split: str) -> list[dict]:
    """One item per page, with labels read from each packet's truth.json."""
    items = []
    for truth_path in sorted((root / split).glob("*/truth.json")):
        truth = json.loads(truth_path.read_text())
        pages = sorted((truth_path.parent / "pages").iterdir())
        for doc in truth["documents"]:
            for k, page in enumerate(doc["pages"]):
                d = page["degradation"]
                items.append(
                    {
                        "packet": truth["packet_id"],
                        "page_number": page["page_number"],
                        "path": str(pages[page["page_number"] - 1]),
                        "doc_type": DOC_TYPES.index(doc["doc_type"]),
                        "first": int(k == 0),
                        "rotation": ROTATIONS.index(d["rotation_deg"]),
                        "clean": d
                        == {
                            "rotation_deg": 0,
                            "skew_deg": 0.0,
                            "blur_sigma": 0.0,
                            "jpeg_quality": None,
                            "fax_noise": 0.0,
                            "checkbox_smudge": 0.0,
                        },
                    }
                )
    return items


def augment(image: Image.Image, rotation_idx: int, rng: random.Random) -> tuple[Image.Image, int]:
    """Random extra quarter turn (label updated to match), small crop and contrast change."""
    k = rng.randrange(4)
    if k:
        image = image.transpose(TURN[90 * k])
        rotation_idx = (rotation_idx + k) % 4
    w, h = image.size
    dx, dy = int(w * rng.uniform(0, 0.04)), int(h * rng.uniform(0, 0.04))
    image = image.crop(
        (dx, dy, w - int(w * rng.uniform(0, 0.04)), h - int(h * rng.uniform(0, 0.04)))
    )
    if rng.random() < 0.5:
        a = np.asarray(image.convert("L"), dtype=np.float32)
        a = np.clip((a - 128) * rng.uniform(0.8, 1.2) + 128 + rng.uniform(-20, 20), 0, 255)
        image = Image.fromarray(a.astype(np.uint8))
    return image, rotation_idx


def git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def main() -> None:
    import timm
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, Dataset

    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/generated")
    ap.add_argument("--train-split", default="classifier_train")
    ap.add_argument("--val-split", default="classifier_val")
    ap.add_argument("--out", default="models/page_sorter")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--size", type=int, default=384)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--smoke", action="store_true", help="tiny CPU run to check the script")
    ap.add_argument(
        "--no-pretrained", action="store_true", help="skip downloading ImageNet weights"
    )
    a = ap.parse_args()
    random.seed(a.seed)
    torch.manual_seed(a.seed)
    root, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    train_items, val_items = load_items(root, a.train_split), load_items(root, a.val_split)
    if a.smoke:
        train_items, val_items = train_items[:24], val_items[:16]
        a.epochs, a.batch, a.size, a.workers = 1, 8, 128, 0
    if not train_items or not val_items:
        raise SystemExit(f"no pages found under {root}/{a.train_split} or {root}/{a.val_split}")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"{len(train_items)} train pages, {len(val_items)} val pages, device {device}")

    class Pages(Dataset):
        def __init__(self, items, train):
            self.items, self.train = items, train

        def __len__(self):
            return len(self.items)

        def __getitem__(self, i):
            it = self.items[i]
            image, rot = Image.open(it["path"]).convert("RGB"), it["rotation"]
            if self.train:
                image, rot = augment(
                    image, rot, random.Random(a.seed * 1_000_003 + i * 31 + random.randrange(10**6))
                )
            x = torch.from_numpy(preprocess(image, a.size))
            return x, it["doc_type"], float(it["first"]), rot

    class Sorter(nn.Module):
        def __init__(self):
            super().__init__()
            self.backbone = timm.create_model(
                "efficientnet_b0", pretrained=not a.no_pretrained, num_classes=0
            )
            n = self.backbone.num_features
            self.doc_type, self.first, self.rot = (
                nn.Linear(n, len(DOC_TYPES)),
                nn.Linear(n, 1),
                nn.Linear(n, 4),
            )

        def forward(self, x):
            f = self.backbone(x)
            return self.doc_type(f), self.first(f), self.rot(f)

    model = Sorter().to(device)
    train_dl = DataLoader(
        Pages(train_items, True), batch_size=a.batch, shuffle=True, num_workers=a.workers
    )
    val_dl = DataLoader(
        Pages(val_items, False), batch_size=a.batch, shuffle=False, num_workers=a.workers
    )
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=a.lr, total_steps=a.epochs * len(train_dl)
    )
    ce, bce = nn.CrossEntropyLoss(), nn.BCEWithLogitsLoss()
    use_amp = device == "cuda"
    scaler = torch.amp.GradScaler(enabled=use_amp)

    def run_val():
        model.eval()
        logits = [[], [], []]
        with torch.no_grad():
            for x, *_ in val_dl:
                for i, o in enumerate(model(x.to(device))):
                    logits[i].append(o.float().cpu().numpy())
        return decode(*(np.concatenate(z) for z in logits))

    best, best_state, history, t0 = -1.0, None, [], time.time()
    for epoch in range(a.epochs):
        model.train()
        total = 0.0
        for x, t, f, r in train_dl:
            x, t, f, r = x.to(device), t.to(device), f.to(device).unsqueeze(1), r.to(device)
            with torch.autocast(device_type=device, enabled=use_amp):
                ot, of, orr = model(x)
                loss = ce(ot, t) + bce(of, f) + ce(orr, r)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item() * len(x)
        report = evaluate(run_val(), val_items, train_items)
        history.append(
            {
                "epoch": epoch + 1,
                "train_loss": round(total / len(train_items), 4),
                "val_type_acc": report["page_type_accuracy"]["all"],
                "val_split_exact": report["bundle_split_exact_match"],
            }
        )
        print(history[-1], flush=True)
        score = report["page_type_accuracy"]["all"] + report["bundle_split_exact_match"]
        if score > best:
            best, best_state = (
                score,
                {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
            )

    model.load_state_dict(best_state)
    final = evaluate(run_val(), val_items, train_items)
    model = model.cpu().eval()
    dummy = torch.zeros(1, 3, a.size, a.size)
    torch.onnx.export(
        model,
        dummy,
        out / "page_sorter.onnx",
        input_names=["pixels"],
        output_names=["doc_type", "first_page", "rotation"],
        dynamic_axes={
            "pixels": {0: "batch"},
            "doc_type": {0: "batch"},
            "first_page": {0: "batch"},
            "rotation": {0: "batch"},
        },
        opset_version=17,
        dynamo=False,
    )
    meta = {
        "doc_types": list(DOC_TYPES),
        "rotations": list(ROTATIONS),
        "input_size": a.size,
        "backbone": "timm/efficientnet_b0.ra_in1k"
        if not a.no_pretrained
        else "efficientnet_b0 (random init)",
        "train_split": a.train_split,
        "val_split": a.val_split,
        "epochs": a.epochs,
        "seed": a.seed,
        "git_commit": git_commit(),
        "smoke_run": a.smoke,
        "minutes": round((time.time() - t0) / 60, 1),
    }
    (out / "page_sorter.json").write_text(json.dumps(meta, indent=1))
    report = json.dumps({**meta, **final, "history": history}, indent=1)
    (out / "page_sorter_metrics.json").write_text(report)
    results = Path("evals/results")
    if not a.smoke and results.is_dir():  # the report card that gets committed
        (results / "page_sorter.json").write_text(report)
    print(json.dumps(final, indent=1))


def evaluate(preds, val_items: list[dict], train_items: list[dict]) -> dict:
    """Report card on the validation pages, with simple baselines next to every number."""

    def acc(xs):
        return round(float(np.mean(xs)), 4) if len(xs) else None

    type_ok = [
        DOC_TYPES[it["doc_type"]] == p.doc_type for it, p in zip(val_items, preds, strict=True)
    ]
    rot_ok = [
        ROTATIONS[it["rotation"]] == p.rotation_deg for it, p in zip(val_items, preds, strict=True)
    ]
    clean = [it["clean"] for it in val_items]
    majority = Counter(it["doc_type"] for it in train_items).most_common(1)[0][0]
    by_packet: dict[str, list[int]] = {}
    for i, it in enumerate(val_items):
        by_packet.setdefault(it["packet"], []).append(i)
    exact, baseline_exact = [], []
    for idx in by_packet.values():
        idx = sorted(idx, key=lambda i: val_items[i]["page_number"])
        truth_starts = [bool(val_items[i]["first"]) for i in idx]
        pages, _ = split_bundle([preds[i] for i in idx])
        exact.append([pc.starts_new_document for pc in pages] == truth_starts)
        baseline_exact.append(all(truth_starts))  # baseline: every page is its own document
    return {
        "val_pages": len(val_items),
        "val_packets": len(by_packet),
        "page_type_accuracy": {
            "all": acc(type_ok),
            "clean_pages": acc([o for o, c in zip(type_ok, clean, strict=True) if c]),
            "damaged_pages": acc([o for o, c in zip(type_ok, clean, strict=True) if not c]),
            "baseline_most_common_type": acc([it["doc_type"] == majority for it in val_items]),
        },
        "rotation_accuracy": {
            "all": acc(rot_ok),
            "baseline_always_upright": acc([it["rotation"] == 0 for it in val_items]),
        },
        "first_page_accuracy": acc(
            [
                bool(it["first"]) == (p.first_page_prob >= 0.5)
                for it, p in zip(val_items, preds, strict=True)
            ]
        ),
        "bundle_split_exact_match": acc(exact),
        "bundle_split_baseline_every_page_new": acc(baseline_exact),
    }


if __name__ == "__main__":
    main()
