"""Packet Verifier contract. Change only with explicit approval (see codeplan.md)."""

from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)

SCHEMA_VERSION = "0.3.0"

# doc_type fields accept any lowercase slug, so a new domain needs no change here.
DocTypeSlug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
MONEY_PATTERN = re.compile(r"-?\d+\.\d{2}")


class DocumentType(str, Enum):
    """Built-in types for the tow_claim domain. Other domains declare their own slugs."""

    TOW_SLIP = "tow_slip"
    REPAIR_INVOICE = "repair_invoice"
    INSURANCE_CLAIM_FORM = "insurance_claim_form"
    DRIVER_ID = "driver_id"
    DAMAGE_PHOTO = "damage_photo"
    UNKNOWN = "unknown"


class FieldType(str, Enum):
    CHECKBOX = "checkbox"
    MONEY = "money"
    DATE = "date"
    TEXT = "text"
    ID_NUMBER = "id_number"


def check_canonical_value(field_type: FieldType, value: str | bool | None) -> None:
    """Raise if value is not in the canonical form for its type. None means 'not read'."""
    if value is None:
        return
    if (field_type is FieldType.CHECKBOX) != isinstance(value, bool):
        raise ValueError("checkbox values must be bool; all other types must be str")
    if field_type is FieldType.MONEY and not MONEY_PATTERN.fullmatch(str(value)):
        raise ValueError("money must look like '1234.50'")
    if field_type is FieldType.DATE:
        if len(str(value)) != 10:
            raise ValueError("date must look like 'YYYY-MM-DD'")
        date.fromisoformat(str(value))


class FieldSpec(BaseModel):
    """What the pipeline should look for in one document type."""

    model_config = ConfigDict(frozen=True)

    field_name: str
    field_type: FieldType
    required: bool = True
    repeated: bool = Field(False, description="True for line-item columns")
    is_sensitive: bool = Field(..., description="PII, financial or health data")


class DomainSpec(BaseModel):
    """A new vertical is a new DomainSpec plus a rule pack, not a change to this file."""

    model_config = ConfigDict(frozen=True)

    domain: DocTypeSlug
    fields_by_doc_type: dict[DocTypeSlug, tuple[FieldSpec, ...]]


class BoundingBox(BaseModel):
    """Normalized [0, 1] coordinates on the page image AS RECEIVED, before any deskew."""

    page_number: int = Field(..., ge=1, description="1-indexed page in the original bundle")
    x1: float = Field(..., ge=0.0, le=1.0)
    y1: float = Field(..., ge=0.0, le=1.0)
    x2: float = Field(..., ge=0.0, le=1.0)
    y2: float = Field(..., ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _corners_in_order(self) -> BoundingBox:
        if not (self.x1 < self.x2 and self.y1 < self.y2):
            raise ValueError("bounding box needs x1 < x2 and y1 < y2")
        return self


class PageQualityMetrics(BaseModel):
    page_number: int = Field(..., ge=1)
    width_px: int = Field(..., ge=1)
    height_px: int = Field(..., ge=1)
    blur_score: float = Field(..., ge=0.0, description="Laplacian variance; lower is blurrier")
    detected_rotation_deg: Literal[0, 90, 180, 270] = 0
    skew_deg: float = Field(0.0, ge=-45.0, le=45.0, description="Small tilt left after rotation")
    ocr_char_density: float = Field(0.0, ge=0.0)


class PageClassification(BaseModel):
    """Page sorter output for one page."""

    page_number: int = Field(..., ge=1)
    doc_type: DocTypeSlug
    type_confidence: float = Field(..., ge=0.0, le=1.0)
    starts_new_document: bool
    boundary_confidence: float = Field(..., ge=0.0, le=1.0)


class SubDocument(BaseModel):
    sub_doc_id: str
    doc_type: DocTypeSlug
    start_page: int = Field(..., ge=1)
    end_page: int = Field(..., ge=1)
    split_confidence: float = Field(..., ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _pages_in_order(self) -> SubDocument:
        if self.end_page < self.start_page:
            raise ValueError("end_page must be >= start_page")
        return self


class RuleStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_CHECKED = "not_checked"  # data missing or rule not applicable; never counts as a pass


class RuleCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_name: str
    status: RuleStatus
    message: str


class ExtractedField(BaseModel):
    field_name: str
    field_type: FieldType
    sub_doc_id: str
    row_index: int | None = Field(None, ge=0, description="Line-item row; None if not repeated")
    is_sensitive: bool

    value: str | bool | None = Field(
        ..., description="Canonical value. None means not found or not parseable"
    )
    raw_value: str | None = Field(None, description="What the model returned, before cleanup")

    # Grounding
    raw_text_match: str | None = None
    ocr_word_ids: list[str] = Field(default_factory=list)
    bbox: BoundingBox | None = None
    grounding_found: bool = False

    # Calibrator signals. None means "not measured", never "fine".
    ocr_confidence: float | None = Field(None, ge=0.0, le=1.0)
    multi_pass_agreement: float | None = Field(None, ge=0.0, le=1.0)
    crop_check_agreement: float | None = Field(
        None, ge=0.0, le=1.0, description="Does a second read of a zoomed crop agree?"
    )
    llm_confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Model self-report; kept only as the baseline to beat"
    )
    rule_checks: list[RuleCheckResult] = Field(default_factory=list)

    # Verdict
    calibrated_confidence: float = Field(..., ge=0.0, le=1.0, description="P(value is correct)")
    needs_human_review: bool
    review_reason: str | None = None

    @model_validator(mode="after")
    def _consistent(self) -> ExtractedField:
        check_canonical_value(self.field_type, self.value)
        if self.grounding_found != (self.bbox is not None):
            raise ValueError("grounding_found must be True exactly when bbox is set")
        if self.needs_human_review and not self.review_reason:
            raise ValueError("a flagged field needs a review_reason")
        return self


class UntrustedText(BaseModel):
    """Text copied from an outside document. It is data, never instructions."""

    model_config = ConfigDict(frozen=True)

    trust: Literal["untrusted"] = "untrusted"
    source_id: str
    text: str


class RunMetadata(BaseModel):
    """Needed for reproducibility and the cost and latency rows of the report card."""

    created_at: AwareDatetime
    schema_version: str = SCHEMA_VERSION
    extraction_model: str
    check_model: str | None = None
    calibrator_version: str | None = None
    input_tokens: int = Field(0, ge=0)
    output_tokens: int = Field(0, ge=0)
    cost_usd: float = Field(0.0, ge=0.0)
    latency_ms: int = Field(0, ge=0)


class VerifiedPacket(BaseModel):
    packet_id: str
    domain: DocTypeSlug
    content_trust: Literal["untrusted"] = Field(
        "untrusted", description="Field values are attacker-controlled too, not only OCR text"
    )
    total_pages: int = Field(..., ge=1)
    sub_documents: list[SubDocument]
    page_classifications: list[PageClassification]
    page_metrics: list[PageQualityMetrics]
    fields: list[ExtractedField]
    packet_rule_checks: list[RuleCheckResult] = Field(
        default_factory=list, description="Cross-document checks, e.g. VIN matches everywhere"
    )
    raw_ocr_text: UntrustedText
    run: RunMetadata

    @computed_field
    @property
    def flagged_field_count(self) -> int:
        return sum(f.needs_human_review for f in self.fields)

    @computed_field
    @property
    def auto_approved_ratio(self) -> float:
        if not self.fields:
            return 0.0
        return 1 - self.flagged_field_count / len(self.fields)

    @model_validator(mode="after")
    def _references_are_valid(self) -> VerifiedPacket:
        docs = {d.sub_doc_id: d for d in self.sub_documents}
        if len(docs) != len(self.sub_documents):
            raise ValueError("sub_doc_id values must be unique")
        covered = sorted(p for d in self.sub_documents for p in range(d.start_page, d.end_page + 1))
        if covered != list(range(1, self.total_pages + 1)):
            raise ValueError("sub_documents must cover every page exactly once")
        for f in self.fields:
            doc = docs.get(f.sub_doc_id)
            if doc is None:
                raise ValueError(f"{f.field_name}: unknown sub_doc_id {f.sub_doc_id!r}")
            if f.bbox and not doc.start_page <= f.bbox.page_number <= doc.end_page:
                raise ValueError(f"{f.field_name}: bbox is outside its sub-document")
        return self
