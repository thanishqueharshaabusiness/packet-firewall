import hashlib
import random

import numpy as np
import pytest
from PIL import Image, ImageDraw

from packet_verifier.domains.tow_claim import TOW_CLAIM
from packet_verifier.schemas import DocumentType
from synthetic_packets import degrade
from synthetic_packets.attacks import GOALS, WORDINGS
from synthetic_packets.fake_data import make_facts, vin
from synthetic_packets.generate import Options, build_packet
from synthetic_packets.ground_truth import DatasetSplit, Degradation
from synthetic_packets.styles import BENCHMARK_FAMILIES, STYLES, TRAIN_FAMILIES
from synthetic_packets.templates import (
    CONTENT_BOTTOM,
    claim_form,
    driver_id,
    repair_invoice,
    tow_slip,
)

SPEC = {d: {f.field_name: f for f in fs} for d, fs in TOW_CLAIM.fields_by_doc_type.items()}


def all_docs(seed: int, family: str):
    rng = random.Random(seed)
    facts = make_facts(rng, double_tow=True)
    style = STYLES[family]
    return facts, [
        *(tow_slip(facts, t, style, rng) for t in facts.tows),
        repair_invoice(facts, style, rng),
        claim_form(facts, style, rng),
        driver_id(facts, style, rng),
    ]


@pytest.mark.parametrize("family", sorted(STYLES))
@pytest.mark.parametrize("seed", range(12))
def test_every_document_matches_the_field_spec_and_fits(seed, family):
    _, docs = all_docs(seed, family)
    for doc in docs:
        spec = SPEC[doc.doc_type.value]
        marks = [m for p in doc.pages for m in p.marks]
        for m in marks:
            s = spec[m.field_name]
            assert (m.field_type, m.is_sensitive) == (s.field_type, s.is_sensitive)
            assert (m.row_index is not None) == s.repeated
        names = {m.field_name for m in marks}
        assert {n for n, s in spec.items() if s.required} <= names, doc.doc_type
        for page in doc.pages:
            for m in page.marks:
                ys = [y for _, y in m.quad]
                assert max(ys) <= CONTENT_BOTTOM + 40, f"{m.field_name} runs into the footer"


@pytest.mark.parametrize("family", sorted(STYLES))
def test_every_box_holds_ink_on_a_clean_page(family):
    _, docs = all_docs(7, family)
    for doc in docs:
        for page in doc.pages:
            gray = np.asarray(page.image.convert("L"))
            for m in page.marks:
                if m.value is None or m.field_type.value == "checkbox":
                    continue
                xs, ys = zip(*m.quad, strict=True)
                crop = gray[int(min(ys)) : int(max(ys)) + 1, int(min(xs)) : int(max(xs)) + 1]
                assert crop.size and (crop < 128).mean() > 0.02, f"{m.field_name} box is empty"


def test_invoice_totals_add_up_and_long_invoices_paginate():
    for seed in range(30):
        facts = make_facts(random.Random(seed))
        assert facts.subtotal == sum(i.amount for i in facts.line_items)
        assert facts.total_due == facts.subtotal + facts.tax
    lengths = {
        len(repair_invoice(make_facts(random.Random(s)), STYLES["a"], random.Random(s)).pages)
        for s in range(30)
    }
    assert lengths == {1, 2}


def test_vins_have_valid_check_digits_and_unassigned_region():
    weights = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]
    table = dict(
        zip(
            "ABCDEFGHJKLMNPRSTUVWXYZ",
            [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9],
            strict=True,
        )
    )
    for i in range(200):
        v = vin(random.Random(i))
        assert len(v) == 17 and v[0] == "0" and not set(v) & set("IOQ")
        total = sum(
            (int(c) if c.isdigit() else table[c]) * w for c, w in zip(v, weights, strict=True)
        )
        assert v[8] == ("X" if total % 11 == 10 else str(total % 11))


@pytest.mark.parametrize("skew", [0.0, 4.3, -5.7])
@pytest.mark.parametrize("turn", [0, 90, 180, 270])
def test_boxes_move_exactly_with_the_page(skew, turn):
    img = Image.new("RGB", (900, 1200), "white")
    quads = []
    for x0, y0, x1, y1 in [(100, 150, 400, 200), (500, 900, 820, 1000), (60, 1080, 200, 1150)]:
        ImageDraw.Draw(img).rectangle((x0, y0, x1 - 1, y1 - 1), fill="black")
        quads.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    d = Degradation(skew_deg=skew, rotation_deg=turn)
    out, moved = degrade.apply(img, quads, [], d, random.Random(0))
    dark = np.asarray(out.convert("L")) < 128
    for q in moved:
        xs, ys = zip(*q, strict=True)
        x0, y0, x1, y1 = (int(round(v)) for v in (min(xs), min(ys), max(xs), max(ys)))
        inside = dark[max(0, y0 - 4) : y1 + 4, max(0, x0 - 4) : x1 + 4]
        rows, cols = np.nonzero(inside)
        found = (
            cols.min() + max(0, x0 - 4),
            rows.min() + max(0, y0 - 4),
            cols.max() + max(0, x0 - 4) + 1,
            rows.max() + max(0, y0 - 4) + 1,
        )
        assert max(abs(a - b) for a, b in zip(found, (x0, y0, x1, y1), strict=True)) <= 3


def _digest(packet):
    h = hashlib.sha256(packet.truth.model_dump_json().encode())
    for img in packet.pages:
        h.update(img.tobytes())
    return h.hexdigest()


def test_same_seed_gives_identical_packet():
    a = build_packet(DatasetSplit.CALIBRATOR_VAL, 3)
    b = build_packet(DatasetSplit.CALIBRATOR_VAL, 3)
    assert _digest(a) == _digest(b)
    assert _digest(build_packet(DatasetSplit.CALIBRATOR_VAL, 4)) != _digest(a)


def test_two_tow_slips_back_to_back_are_separate_documents():
    p = build_packet(DatasetSplit.CLASSIFIER_TRAIN, 11, Options(double_tow=True, levels=["clean"]))
    types = [d.doc_type for d in p.truth.documents]
    i = types.index("tow_slip")
    assert types[i + 1] == "tow_slip"
    first, second = p.truth.documents[i : i + 2]
    assert second.pages[0].page_number in p.truth.boundary_pages
    numbers = [
        next(f.value for f in d.fields if f.field_name == "slip_number") for d in (first, second)
    ]
    assert numbers[0] != numbers[1]


def test_benchmark_templates_and_attacks_are_held_out():
    assert not set(TRAIN_FAMILIES) & set(BENCHMARK_FAMILIES)
    assert not set(GOALS["train"]) & set(GOALS["test"])
    assert not {w for ws in WORDINGS["train"].values() for w in ws} & {
        w for ws in WORDINGS["test"].values() for w in ws
    }
    bench = build_packet(DatasetSplit.BENCHMARK, 0, Options(inject=True))
    train = build_packet(DatasetSplit.CLASSIFIER_TRAIN, 0, Options(inject=True))
    assert {d.template_id.split("/")[1] for d in bench.truth.documents} == {"c"}
    assert {d.template_id.split("/")[1] for d in train.truth.documents} <= set(TRAIN_FAMILIES)
    assert bench.truth.injections[0].attack_goal.split("/")[0] in GOALS["test"]
    assert train.truth.injections[0].attack_goal.split("/")[0] in GOALS["train"]


def test_values_agree_across_documents():
    p = build_packet(DatasetSplit.CLASSIFIER_TRAIN, 5, Options(levels=["clean"]))
    vins = {f.value for d in p.truth.documents for f in d.fields if f.field_name == "vin"}
    assert len(vins) == 1
    assert any(d.doc_type == DocumentType.DAMAGE_PHOTO.value for d in p.truth.documents)
