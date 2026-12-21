import numpy as np
import pytest
from PIL import Image

from packet_verifier.page_sorter import (
    DOC_TYPES,
    INPUT_SIZE,
    PagePrediction,
    decode,
    preprocess,
    split_bundle,
)


def p(doc_type, first=0.9, conf=0.95):
    return PagePrediction(doc_type, conf, first, 0, 0.99)


def test_preprocess_keeps_aspect_and_normalises():
    x = preprocess(Image.new("RGB", (1700, 2200), "black"))
    assert x.shape == (3, INPUT_SIZE, INPUT_SIZE) and x.dtype == np.float32
    col = x[0, INPUT_SIZE // 2]
    assert col[0] > col[INPUT_SIZE // 2]  # white padding at the sides, black page in the middle


def test_decode_maps_logits_to_labels():
    t = np.zeros((1, len(DOC_TYPES)))
    t[0, DOC_TYPES.index("tow_slip")] = 5
    r = np.array([[0.0, 0.0, 6.0, 0.0]])
    (pred,) = decode(t, np.array([[3.0]]), r)
    assert pred.doc_type == "tow_slip" and pred.rotation_deg == 180
    assert pred.first_page_prob > 0.9 and 0.9 < pred.type_confidence <= 1


def test_two_tow_slips_back_to_back_are_two_documents():
    pages, docs = split_bundle([p("tow_slip"), p("tow_slip"), p("repair_invoice")])
    assert [d.doc_type for d in docs] == ["tow_slip", "tow_slip", "repair_invoice"]
    assert [pc.starts_new_document for pc in pages] == [True, True, True]


def test_invoice_continuation_and_photos_stay_together():
    preds = [
        p("repair_invoice"),
        p("repair_invoice", first=0.1),
        p("damage_photo"),
        p("damage_photo"),
        p("damage_photo", first=0.95),
        p("driver_id"),
    ]
    _, docs = split_bundle(preds)
    assert [(d.doc_type, d.start_page, d.end_page) for d in docs] == [
        ("repair_invoice", 1, 2),
        ("damage_photo", 3, 5),
        ("driver_id", 6, 6),
    ]
    assert docs[0].split_confidence == pytest.approx(0.9)


def test_first_page_always_starts_a_document():
    pages, docs = split_bundle([p("insurance_claim_form", first=0.01)])
    assert pages[0].starts_new_document and docs[0].start_page == 1
