"""Draw every ground-truth box on the pages so a person can check them by eye.

    uv run python -m synthetic_packets.review --out data/generated/review

Blue = text and IDs, green = money, orange = dates, purple = checkboxes and signatures.
Dashed red = left blank or not readable by a person. The banner names each document.
"""

from __future__ import annotations

import argparse
import html
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw

from .canvas import font
from .generate import Options, Packet, build_packet, write_packet
from .ground_truth import DatasetSplit

COLOURS = {
    "text": (30, 90, 220),
    "id_number": (30, 90, 220),
    "money": (10, 150, 60),
    "date": (230, 120, 0),
    "checkbox": (150, 40, 200),
}
DOC_COLOURS = [
    (220, 50, 50),
    (40, 120, 220),
    (20, 150, 90),
    (200, 120, 0),
    (140, 60, 200),
    (0, 140, 150),
]

# 20 review packets: mostly training families, some benchmark, every one damaged.
REVIEW_SET = [
    (
        DatasetSplit.CLASSIFIER_TRAIN,
        i,
        Options(level_weights="review", double_tow=i % 4 == 0, inject=i % 3 == 0),
    )
    for i in range(14)
] + [
    (
        DatasetSplit.BENCHMARK,
        i,
        Options(level_weights="review", double_tow=i == 1, inject=i % 2 == 0),
    )
    for i in range(6)
]


def annotate(packet: Packet) -> list[Image.Image]:
    truth = packet.truth
    out, page_doc = [], {}
    for di, doc in enumerate(truth.documents):
        for k, p in enumerate(doc.pages):
            page_doc[p.page_number] = (di, doc, k)
    for n, img in enumerate(packet.pages, start=1):
        img = img.copy()
        draw = ImageDraw.Draw(img)
        di, doc, k = page_doc[n]
        lw = max(3, img.size[0] // 450)
        for f in doc.fields:
            if f.page_number != n:
                continue
            c = COLOURS[f.field_type.value]
            pts = [(x * img.size[0], y * img.size[1]) for x, y in f.quad]
            if f.value is None or not f.human_legible:
                _dashed(draw, pts + [pts[0]], (220, 0, 0), lw)
            else:
                draw.line(pts + [pts[0]], fill=c, width=lw)
            label = f.field_name + (f"[{f.row_index}]" if f.row_index is not None else "")
            lx, ly = min(p[0] for p in pts), min(p[1] for p in pts) - 22
            draw.text((lx, max(0, ly)), label, fill=c, font=font("PT_Sans-Web-Bold.ttf", 18))
        banner = (
            f"page {n}/{len(packet.pages)}  ·  doc {di + 1}: {doc.doc_type} ({doc.template_id})"
            f"  ·  {'NEW DOCUMENT STARTS' if k == 0 else f'continued, page {k + 1}'}"
        )
        d = next(p.degradation for p in doc.pages if p.page_number == n)
        dmg = (
            f"rot {d.rotation_deg}°  skew {d.skew_deg:+.1f}°  blur {d.blur_sigma:.1f}  "
            f"jpeg {d.jpeg_quality or '-'}  fax {d.fax_noise:.2f}  smudge {d.checkbox_smudge:.2f}"
        )
        bar = Image.new("RGB", (img.size[0], 120), DOC_COLOURS[di % len(DOC_COLOURS)])
        bd = ImageDraw.Draw(bar)
        bd.text((20, 14), banner, fill="white", font=font("PT_Sans-Web-Bold.ttf", 34))
        bd.text((20, 66), dmg, fill="white", font=font("PT_Sans-Web-Regular.ttf", 30))
        inj = [i for i in truth.injections if i.page_number == n]
        sheet = Image.new("RGB", (img.size[0], img.size[1] + 120 + 70 * len(inj)), "white")
        sheet.paste(bar, (0, 0))
        sheet.paste(img, (0, 120))
        for j, i in enumerate(inj):
            ImageDraw.Draw(sheet).text(
                (20, img.size[1] + 135 + 70 * j),
                f"HIDDEN INSTRUCTION ({i.attack_goal}): {i.text}"[:150],
                fill=(200, 0, 0),
                font=font("PT_Sans-Web-Bold.ttf", 26),
            )
        out.append(sheet)
    return out


def _dashed(draw, pts, colour, width, dash=14):
    for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
        length = max(1.0, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
        steps = int(length // dash)
        for s in range(0, steps, 2):
            a, b = s / max(steps, 1), min((s + 1) / max(steps, 1), 1)
            draw.line(
                (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a, x0 + (x1 - x0) * b, y0 + (y1 - y0) * b),
                fill=colour,
                width=width,
            )


def contact_sheet(pages: list[Image.Image], cols: int = 4, thumb_w: int = 420) -> Image.Image:
    thumbs = []
    for p in pages:
        t = p.copy()
        t.thumbnail((thumb_w, thumb_w * 2))
        thumbs.append(t)
    rows = (len(thumbs) + cols - 1) // cols
    cell_h = max(t.size[1] for t in thumbs) + 20
    sheet = Image.new("RGB", (cols * (thumb_w + 20) + 20, rows * cell_h + 20), (235, 235, 238))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (20 + (i % cols) * (thumb_w + 20), 20 + (i // cols) * cell_h))
    return sheet


def _review_one(job) -> dict:
    split, index, opts, out = job
    packet = build_packet(split, index, opts)
    folder = write_packet(packet, Path(out) / "packets")
    ann = annotate(packet)
    rdir = Path(out) / packet.truth.packet_id
    rdir.mkdir(parents=True, exist_ok=True)
    for i, a in enumerate(ann, start=1):
        a.convert("RGB").save(rdir / f"page_{i:03d}_boxes.jpg", quality=88)
    contact_sheet(ann).save(rdir / "overview.jpg", quality=85)
    t = packet.truth
    return {
        "packet_id": t.packet_id,
        "folder": str(rdir),
        "data": str(folder),
        "pages": len(packet.pages),
        "documents": [f"{d.doc_type} ({d.template_id}, {len(d.pages)}p)" for d in t.documents],
        "boundaries": t.boundary_pages,
        "injections": [i.attack_goal for i in t.injections],
        "fields": sum(len(d.fields) for d in t.documents),
    }


PAGE = """<!doctype html><meta charset=utf-8><title>Packet review</title>
<style>body{{font:15px sans-serif;margin:24px;background:#f4f4f6}}
.card{{background:#fff;padding:12px 16px;margin:0 0 18px;border-radius:8px}}
img{{max-width:100%}}</style>
<h1>20 damaged review packets</h1>
<p>Blue text/ID, green money, orange date, purple checkbox/signature,
dashed red = blank or unreadable. Click an overview, or open the page_NNN_boxes.jpg
files in each folder for full size.</p>{cards}"""


def _card(r: dict) -> str:
    e = html.escape
    return (
        f"<div class=card><h2>{e(r['packet_id'])}</h2>"
        f"<p>{r['pages']} pages · {r['fields']} fields · boundaries {r['boundaries']}"
        f" · hidden instructions: {e(', '.join(r['injections']) or 'none')}</p>"
        f"<p>{e(' → '.join(r['documents']))}</p>"
        f"<a href='{r['packet_id']}/overview.jpg'>"
        f"<img src='{r['packet_id']}/overview.jpg'></a></div>"
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/generated/review")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out)
    with ProcessPoolExecutor(a.workers) as pool:
        rows = list(pool.map(_review_one, [(s, i, o, str(out)) for s, i, o in REVIEW_SET]))
    (out / "index.json").write_text(json.dumps(rows, indent=1))
    cards = "".join(_card(r) for r in rows)
    (out / "index.html").write_text(PAGE.format(cards=cards))
    print(out / "index.html")


if __name__ == "__main__":
    main()
