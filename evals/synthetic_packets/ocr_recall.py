"""How often does local OCR find each true value, on clean pages versus the same pages damaged?

    uv run python -m synthetic_packets.ocr_recall --packets 8

Same packets twice: once undamaged, once with the review damage mix, so the difference is
caused by damage alone. "In box" means the OCR words inside the true box contain the value;
"on page" means the value appears anywhere in the page's OCR text.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .generate import Options, build_packet
from .ground_truth import DatasetSplit

_engine = None


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def damage_group(d) -> str:
    if d.rotation_deg in (90, 270):
        return "turned 90/270"
    if d.rotation_deg == 180:
        return "upside down"
    if d == type(d)():
        return "clean"
    if d.blur_sigma >= 1.2 or d.fax_noise >= 0.4 or d.jpeg_quality and d.jpeg_quality < 45:
        return "heavy damage, upright"
    return "light damage, upright"


def _score(job: tuple[int, bool]) -> list[dict]:
    global _engine
    index, damaged = job
    if _engine is None:
        from packet_verifier.ocr import OcrEngine

        _engine = OcrEngine(threads=2)
    opts = Options(level_weights="review") if damaged else Options(levels=["clean"])
    packet = build_packet(DatasetSplit.CALIBRATOR_VAL, index, opts)
    rows = []
    for doc in packet.truth.documents:
        for page in doc.pages:
            fields = [
                f
                for f in doc.fields
                if f.page_number == page.page_number
                and f.rendered_text
                and f.field_type.value != "checkbox"
            ]
            if not fields:
                continue
            words = _engine.read(packet.pages[page.page_number - 1], page.page_number)
            page_text = norm(" ".join(w.text for w in words))
            for f in fields:
                b, target = f.bbox, norm(f.rendered_text)
                pad = 0.01
                inside = [
                    w
                    for w in words
                    if b.x1 - pad <= (w.x1 + w.x2) / 2 <= b.x2 + pad
                    and b.y1 - pad <= (w.y1 + w.y2) / 2 <= b.y2 + pad
                ]
                rows.append(
                    {
                        "group": damage_group(page.degradation),
                        "damaged_run": damaged,
                        "field_type": f.field_type.value,
                        "doc_type": doc.doc_type,
                        "in_box": target in norm("".join(w.text for w in inside)),
                        "on_page": target in page_text,
                    }
                )
    return rows


def summarise(rows: list[dict], key: str) -> dict:
    out = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        c = out[r[key]]
        c[0] += 1
        c[1] += r["in_box"]
        c[2] += r["on_page"]
    return {
        k: {"fields": n, "in_box": round(a / n, 3), "on_page": round(p / n, 3)}
        for k, (n, a, p) in sorted(out.items())
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--packets", type=int, default=8)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", default="evals/results/ocr_recall.json")
    a = ap.parse_args()
    t0 = time.time()
    jobs = [(i, dmg) for i in range(a.packets) for dmg in (False, True)]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = [r for part in pool.map(_score, jobs) for r in part]
    clean = [r for r in rows if not r["damaged_run"]]
    damaged = [r for r in rows if r["damaged_run"]]
    report = {
        "what": "RapidOCR 3.x word boxes on synthetic tow claim pages (calibrator_val split)",
        "packets": a.packets,
        "seconds": round(time.time() - t0),
        "clean_run": summarise(clean, "damaged_run"),
        "damaged_run": summarise(damaged, "damaged_run"),
        "damaged_by_group": summarise(damaged, "group"),
        "damaged_by_field_type": summarise(damaged, "field_type"),
        "clean_by_field_type": summarise(clean, "field_type"),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
