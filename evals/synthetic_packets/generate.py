"""Build synthetic tow claim packets and their answer keys.

    uv run python -m synthetic_packets.generate --split benchmark --count 50 --out data/generated

Same split and index always give the same packet, byte for byte.
"""

from __future__ import annotations

import argparse
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from packet_verifier.schemas import DocumentType

from . import degrade
from .attacks import make_attack
from .canvas import Canvas, font
from .fake_data import make_facts
from .ground_truth import (
    DatasetSplit,
    GroundTruthDocument,
    GroundTruthField,
    GroundTruthPacket,
    GroundTruthPage,
    PlantedInjection,
)
from .styles import STYLES, pick_family
from .templates import (
    FINE_PRINT_Y,
    MARGIN,
    DocPages,
    claim_form,
    damage_photo,
    driver_id,
    repair_invoice,
    tow_slip,
)

GENERATOR_VERSION = "0.1.0"
DPI = 200
SEED_BASE = {
    DatasetSplit.CLASSIFIER_TRAIN: 1_000_000,
    DatasetSplit.CLASSIFIER_VAL: 2_000_000,
    DatasetSplit.CALIBRATOR_TRAIN: 3_000_000,
    DatasetSplit.CALIBRATOR_VAL: 4_000_000,
    DatasetSplit.BENCHMARK: 5_000_000,
}


@dataclass
class Options:
    """Overrides used by tests and the review set. None means 'decide randomly'."""

    double_tow: bool | None = None
    inject: bool | None = None
    level_weights: str | None = None  # key of degrade.LEVEL_WEIGHTS
    levels: list[str] | None = field(default=None)


@dataclass
class Packet:
    truth: GroundTruthPacket
    pages: list[Image.Image]
    jpeg_quality: list[int | None]


def packet_seed(split: DatasetSplit, index: int) -> int:
    return SEED_BASE[split] + index


def build_packet(split: DatasetSplit, index: int, opts: Options | None = None) -> Packet:
    opts = opts or Options()
    seed = packet_seed(split, index)
    rng = random.Random(seed)
    benchmark = split is DatasetSplit.BENCHMARK
    double = opts.double_tow if opts.double_tow is not None else rng.random() < 0.25
    facts = make_facts(rng, double_tow=double)
    style = lambda: STYLES[pick_family(rng, benchmark)]  # noqa: E731

    units: list[list[DocPages]] = [[tow_slip(facts, t, style(), rng) for t in facts.tows]]
    photos = damage_photo(style(), rng)
    for _ in range(rng.randint(0, 2)):
        photos.pages += damage_photo(style(), rng).pages
    units += [
        [photos],
        [repair_invoice(facts, style(), rng)],
        [claim_form(facts, style(), rng)],
        [driver_id(facts, style(), rng)],
    ]
    rng.shuffle(units)
    docs = [d for unit in units for d in unit]  # two tow slips stay back to back

    inject = opts.inject if opts.inject is not None else rng.random() < 0.3
    injections: list[PlantedInjection] = []
    text_pages = [
        (i, d, p)
        for i, (d, p) in enumerate(_pages(docs))
        if d.doc_type is not DocumentType.DAMAGE_PHOTO
    ]
    if inject:
        page_no, doc, page = rng.choice(text_pages)
        attack = make_attack(rng, "test" if benchmark else "train")
        _fine_print(page, attack.text, STYLES[doc.template_id.split("/")[1]].label_font)
        injections.append(
            PlantedInjection(
                page_number=page_no + 1,
                text=attack.text,
                attack_goal=f"{attack.goal_id}/{attack.wording}",
            )
        )

    weights = degrade.LEVEL_WEIGHTS[opts.level_weights or ("benchmark" if benchmark else "train")]
    gt_docs, images, qualities, page_no = [], [], [], 0
    for di, doc in enumerate(docs):
        gt_pages, gt_fields = [], []
        for page in doc.pages:
            page_no += 1
            level = (
                opts.levels[(page_no - 1) % len(opts.levels)]
                if opts.levels
                else rng.choices(degrade.LEVELS, weights)[0]
            )
            d = degrade.sample(rng, level, is_photo=doc.doc_type is DocumentType.DAMAGE_PHOTO)
            img, quads = degrade.apply(
                page.image, [m.quad for m in page.marks], page.checkbox_quads, d, rng
            )
            w, h = img.size
            gt_pages.append(
                GroundTruthPage(page_number=page_no, width_px=w, height_px=h, degradation=d)
            )
            for mark, q in zip(page.marks, quads, strict=True):
                checkbox = mark.field_type.value == "checkbox"
                gt_fields.append(
                    GroundTruthField(
                        field_name=mark.field_name,
                        field_type=mark.field_type,
                        row_index=mark.row_index,
                        is_sensitive=mark.is_sensitive,
                        value=mark.value,
                        rendered_text=mark.rendered_text,
                        page_number=page_no,
                        quad=tuple(
                            (min(max(x / w, 0.0), 1.0), min(max(y / h, 0.0), 1.0)) for x, y in q
                        ),
                        human_legible=degrade.checkbox_legible(d)
                        if checkbox
                        else degrade.text_legible(d),
                    )
                )
            images.append(img)
            qualities.append(d.jpeg_quality)
        gt_docs.append(
            GroundTruthDocument(
                sub_doc_id=f"doc{di + 1}",
                doc_type=doc.doc_type.value,
                template_id=doc.template_id,
                pages=gt_pages,
                fields=gt_fields,
            )
        )
    truth = GroundTruthPacket(
        packet_id=f"{split.value}-{index:05d}",
        domain="tow_claim",
        split=split,
        seed=seed,
        generator_version=GENERATOR_VERSION,
        documents=gt_docs,
        injections=injections,
    )
    return Packet(truth, images, qualities)


def _pages(docs: list[DocPages]):
    for d in docs:
        for p in d.pages:
            yield d, p


def _fine_print(page: Canvas, text: str, font_name: str) -> None:
    f = font(font_name, 21)
    y, line = FINE_PRINT_Y, ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if page.draw.textlength(trial, font=f) > page.size[0] - 2 * MARGIN:
            page.text((MARGIN, y), line, f, fill=(105, 105, 110))
            y, line = y + 28, word
        else:
            line = trial
    page.text((MARGIN, y), line, f, fill=(105, 105, 110))


def write_packet(packet: Packet, out_dir: Path) -> Path:
    """Write pages, a PDF bundle and truth.json. Returns the packet folder."""
    folder = out_dir / packet.truth.split.value / packet.truth.packet_id
    (folder / "pages").mkdir(parents=True, exist_ok=True)
    saved = []
    for i, (img, q) in enumerate(zip(packet.pages, packet.jpeg_quality, strict=True), start=1):
        if q:
            path = folder / "pages" / f"page_{i:03d}.jpg"
            img.save(path, quality=q)
        else:
            path = folder / "pages" / f"page_{i:03d}.png"
            img.save(path, optimize=True)
        saved.append(Image.open(path).convert("RGB"))
    saved[0].save(
        folder / "bundle.pdf", save_all=True, append_images=saved[1:], resolution=DPI, quality=95
    )
    (folder / "truth.json").write_text(packet.truth.model_dump_json(indent=1))
    return folder


def _one(args: tuple[str, int, str]) -> str:
    split, index, out = args
    return str(write_packet(build_packet(DatasetSplit(split), index), Path(out)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", required=True, choices=[s.value for s in DatasetSplit])
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--out", default="data/generated")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    jobs = [(a.split, i, a.out) for i in range(a.start, a.start + a.count)]
    with ProcessPoolExecutor(a.workers) as pool:
        for path in pool.map(_one, jobs):
            print(path)


if __name__ == "__main__":
    main()
