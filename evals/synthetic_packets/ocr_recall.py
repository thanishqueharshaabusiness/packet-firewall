"""How often does local OCR find each true value: clean, damaged, and damaged but turned upright?

    uv run python -m synthetic_packets.ocr_recall --packets 5

The same packets are read three times:
  clean    no damage at all
  damaged  the review damage mix, read as received
  fixed    the same damaged pages, turned upright and levelled before OCR. The turn comes
           from the answer key, so this is the best a perfect orientation detector could do;
           the page sorter's own orientation guesses are measured once it is trained.
  turned / turned_fixed
           clean pages given ONLY a quarter turn (90, 180, 270 in rotation), read as received
           and then upright. This isolates what fixing orientation is worth.
"In box" means the OCR words inside the true box contain the value; "on page" means the value
appears anywhere in the page's OCR text.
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
RUNS = {
    "clean": (False, False),
    "damaged": (True, False),
    "fixed": (True, True),
    "turned": (False, False),
    "turned_fixed": (False, True),
}
TURNS = (90, 180, 270)


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def damage_group(d) -> str:
    if d.rotation_deg in (90, 270):
        return "turned 90/270"
    if d.rotation_deg == 180:
        return "upside down"
    if d == type(d)():
        return "clean"
    if d.blur_sigma >= 1.2 or d.fax_noise >= 0.4 or (d.jpeg_quality and d.jpeg_quality < 45):
        return "heavy damage, upright"
    return "light damage, upright"


def _score(job: tuple[int, str]) -> list[dict]:
    global _engine
    from packet_verifier.ocr import OcrEngine, read_page

    index, run = job
    damaged, fixed = RUNS[run]
    if _engine is None:
        _engine = OcrEngine(threads=2)
    opts = Options(level_weights="review") if damaged else Options(levels=["clean"])
    packet = build_packet(DatasetSplit.CALIBRATOR_VAL, index, opts)
    if run.startswith("turned"):
        packet = _turn_pages(packet)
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
            image = packet.pages[page.page_number - 1]
            if fixed:
                rot = page.degradation.rotation_deg
                words = read_page(_engine, image, page.page_number, rotation_deg=rot)
            else:
                words = _engine.read(image, page.page_number)
            page_text = norm(" ".join(w.text for w in words))
            for f in fields:
                b, target, pad = f.bbox, norm(f.rendered_text), 0.01
                inside = [
                    w
                    for w in words
                    if b.x1 - pad <= (w.x1 + w.x2) / 2 <= b.x2 + pad
                    and b.y1 - pad <= (w.y1 + w.y2) / 2 <= b.y2 + pad
                ]
                rows.append(
                    {
                        "run": run,
                        "group": damage_group(page.degradation),
                        "field_type": f.field_type.value,
                        "in_box": target in norm("".join(w.text for w in inside)),
                        "on_page": target in page_text,
                    }
                )
    return rows


def _turn_pages(packet):
    """Give every text page of a clean packet a quarter turn, moving the answer-key boxes too."""
    import random

    from . import degrade
    from .ground_truth import Degradation, GroundTruthField

    docs, pages, k = [], list(packet.pages), 0
    for doc in packet.truth.documents:
        new_pages, new_fields = [], list(doc.fields)
        for page in doc.pages:
            if doc.doc_type == "damage_photo":
                new_pages.append(page)
                continue
            turn = TURNS[k % len(TURNS)]
            k += 1
            d = Degradation(rotation_deg=turn)
            img = pages[page.page_number - 1]
            w, h = img.size
            mine = [i for i, f in enumerate(new_fields) if f.page_number == page.page_number]
            quads = [[(x * w, y * h) for x, y in new_fields[i].quad] for i in mine]
            turned, moved = degrade.apply(img, quads, [], d, random.Random(0))
            tw, th = turned.size
            for i, q in zip(mine, moved, strict=True):
                norm_q = tuple((x / tw, y / th) for x, y in q)
                new_fields[i] = GroundTruthField(
                    **{**new_fields[i].model_dump(exclude={"bbox"}), "quad": norm_q}
                )
            pages[page.page_number - 1] = turned
            new_pages.append(
                page.model_copy(update={"degradation": d, "width_px": tw, "height_px": th})
            )
        docs.append(doc.model_copy(update={"pages": new_pages, "fields": new_fields}))
    packet.truth = packet.truth.model_copy(update={"documents": docs})
    packet.pages = pages
    return packet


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
    ap.add_argument("--packets", type=int, default=5)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", default="evals/results/ocr_recall.json")
    a = ap.parse_args()
    t0 = time.time()
    jobs = [(i, run) for i in range(a.packets) for run in RUNS]
    with ProcessPoolExecutor(a.workers) as pool:
        rows = [r for part in pool.map(_score, jobs) for r in part]
    by_run = {run: [r for r in rows if r["run"] == run] for run in RUNS}
    report = {
        "what": "RapidOCR 3.x word boxes on synthetic tow claim pages (calibrator_val split)",
        "fixed_run_note": "turned upright using the TRUE rotation; skew estimated by pre-flight",
        "packets": a.packets,
        "seconds": round(time.time() - t0),
        "overall": summarise(rows, "run"),
        "damaged_by_group": summarise(by_run["damaged"], "group"),
        "fixed_by_group": summarise(by_run["fixed"], "group"),
        "turn_only_as_received": summarise(by_run["turned"], "group"),
        "turn_only_fixed": summarise(by_run["turned_fixed"], "group"),
        "damaged_by_field_type": summarise(by_run["damaged"], "field_type"),
        "fixed_by_field_type": summarise(by_run["fixed"], "field_type"),
        "clean_by_field_type": summarise(by_run["clean"], "field_type"),
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
