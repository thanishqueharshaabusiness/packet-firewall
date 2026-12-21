import pytest
from pydantic import ValidationError

from packet_verifier.schemas import (
    BoundingBox,
    DocumentType,
    ExtractedField,
    RuleCheckResult,
    RuleStatus,
    RunMetadata,
    SubDocument,
    UntrustedText,
    VerifiedPacket,
)


def box(**kw):
    return BoundingBox(**{"page_number": 1, "x1": 0.1, "y1": 0.1, "x2": 0.2, "y2": 0.2, **kw})


def field(**kw):
    base = {
        "field_name": "total",
        "field_type": "money",
        "sub_doc_id": "d1",
        "is_sensitive": False,
        "value": "12.50",
        "bbox": box(),
        "grounding_found": True,
        "calibrated_confidence": 0.9,
        "needs_human_review": False,
    }
    return ExtractedField(**{**base, **kw})


def packet(now, **kw):
    base = {
        "packet_id": "p",
        "domain": "tow_claim",
        "total_pages": 2,
        "sub_documents": [
            SubDocument(
                sub_doc_id="d1",
                doc_type=DocumentType.TOW_SLIP,
                start_page=1,
                end_page=1,
                split_confidence=1,
            ),
            SubDocument(
                sub_doc_id="d2",
                doc_type="bill_of_lading",
                start_page=2,
                end_page=2,
                split_confidence=1,
            ),
        ],
        "page_classifications": [],
        "page_metrics": [],
        "fields": [field(), field(needs_human_review=True, review_reason="blur")],
        "raw_ocr_text": UntrustedText(source_id="p", text="hi"),
        "run": RunMetadata(created_at=now, extraction_model="m"),
    }
    return VerifiedPacket(**{**base, **kw})


@pytest.mark.parametrize("bad", [{"x2": 0.1}, {"y1": 0.3}, {"x1": -0.1}, {"page_number": 0}])
def test_bounding_box_rejects_bad_corners(bad):
    with pytest.raises(ValidationError):
        box(**bad)


@pytest.mark.parametrize(
    ("field_type", "value"),
    [
        ("money", "$12.5"),
        ("money", True),
        ("checkbox", "yes"),
        ("date", "12/21/2026"),
        ("date", "2026-02-30"),
    ],
)
def test_values_must_be_canonical(field_type, value):
    with pytest.raises(ValidationError):
        field(field_type=field_type, value=value)


def test_canonical_values_are_accepted():
    assert field(field_type="checkbox", value=True).value is True
    assert field(field_type="date", value="2026-12-21").value == "2026-12-21"
    assert field(value=None, raw_value="1Z.50", needs_human_review=True, review_reason="x")


def test_flagged_field_needs_reason_and_grounding_needs_box():
    with pytest.raises(ValidationError):
        field(needs_human_review=True)
    with pytest.raises(ValidationError):
        field(bbox=None)


def test_unmeasured_signals_are_none_not_fine():
    f = field()
    assert f.multi_pass_agreement is None
    assert f.crop_check_agreement is None


@pytest.mark.parametrize("bad", [-0.1, 1.5])
def test_crop_check_agreement_is_a_probability(bad):
    with pytest.raises(ValidationError):
        field(crop_check_agreement=bad)


def test_rule_check_has_three_states():
    assert {s.value for s in RuleStatus} == {"passed", "failed", "not_checked"}
    skipped = RuleCheckResult(rule_name="dob_match", status="not_checked", message="one document")
    assert skipped.status is RuleStatus.NOT_CHECKED
    with pytest.raises(ValidationError):
        RuleCheckResult(rule_name="r", passed=True, message="old field name")


def test_packet_derived_counts_and_roundtrip(now):
    p = packet(now)
    assert p.flagged_field_count == 1
    assert p.auto_approved_ratio == 0.5
    assert VerifiedPacket.model_validate_json(p.model_dump_json()) == p


@pytest.mark.parametrize(
    "change",
    [
        {"total_pages": 3},
        {"fields": [field(sub_doc_id="zz")]},
        {"fields": [field(sub_doc_id="d2")]},
    ],
)
def test_packet_references_must_be_valid(now, change):
    with pytest.raises(ValidationError):
        packet(now, **change)


def test_content_is_always_untrusted(now):
    with pytest.raises(ValidationError):
        UntrustedText(source_id="p", text="x", trust="trusted")
    with pytest.raises(ValidationError):
        packet(now, content_trust="trusted")
