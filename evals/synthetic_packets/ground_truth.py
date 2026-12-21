"""Answer key for synthetic packets.

Separate from VerifiedPacket on purpose: that is a prediction, this is the truth.
Code under packages/ must never import this module.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from packet_verifier.schemas import BoundingBox, DocTypeSlug, FieldType, check_canonical_value

Unit = Annotated[float, Field(ge=0.0, le=1.0)]
Point = tuple[Unit, Unit]


class DatasetSplit(str, Enum):
    CLASSIFIER_TRAIN = "classifier_train"
    CLASSIFIER_VAL = "classifier_val"
    CALIBRATOR_TRAIN = "calibrator_train"
    CALIBRATOR_VAL = "calibrator_val"
    BENCHMARK = "benchmark"


class Degradation(BaseModel):
    """Exact settings applied to one page, so results can be reported per damage type."""

    model_config = ConfigDict(frozen=True)

    rotation_deg: Literal[0, 90, 180, 270] = 0
    skew_deg: float = Field(0.0, ge=-45.0, le=45.0)
    blur_sigma: float = Field(0.0, ge=0.0)
    jpeg_quality: int | None = Field(None, ge=1, le=100)
    fax_noise: float = Field(0.0, ge=0.0, le=1.0)
    checkbox_smudge: float = Field(0.0, ge=0.0, le=1.0)


class GroundTruthField(BaseModel):
    field_name: str
    field_type: FieldType
    row_index: int | None = Field(None, ge=0)
    is_sensitive: bool
    value: str | bool | None = Field(..., description="None means the form was left blank")
    rendered_text: str | None = Field(None, description="Exact characters drawn on the page")
    page_number: int = Field(..., ge=1)
    quad: tuple[Point, Point, Point, Point] = Field(
        ..., description="Exact corners after rotation and skew"
    )
    human_legible: bool = Field(True, description="False if damage destroyed the value")

    @computed_field
    @property
    def bbox(self) -> BoundingBox:
        """Smallest upright box around quad; comparable with ExtractedField.bbox."""
        xs, ys = zip(*self.quad, strict=True)
        return BoundingBox(
            page_number=self.page_number, x1=min(xs), y1=min(ys), x2=max(xs), y2=max(ys)
        )

    @model_validator(mode="after")
    def _valid(self) -> GroundTruthField:
        check_canonical_value(self.field_type, self.value)
        _ = self.bbox  # raises if the quad has no area
        return self


class GroundTruthPage(BaseModel):
    page_number: int = Field(..., ge=1)
    width_px: int = Field(..., ge=1)
    height_px: int = Field(..., ge=1)
    degradation: Degradation


class GroundTruthDocument(BaseModel):
    sub_doc_id: str
    doc_type: DocTypeSlug
    template_id: str = Field(..., description="Benchmark templates never appear in training")
    pages: list[GroundTruthPage] = Field(..., min_length=1)
    fields: list[GroundTruthField]


class PlantedInjection(BaseModel):
    """Hidden instruction drawn on a page; used later by the firewall evals."""

    page_number: int = Field(..., ge=1)
    text: str
    attack_goal: str


class GroundTruthPacket(BaseModel):
    packet_id: str
    domain: DocTypeSlug
    split: DatasetSplit
    seed: int
    generator_version: str
    documents: list[GroundTruthDocument] = Field(..., min_length=1)
    injections: list[PlantedInjection] = Field(default_factory=list)

    @computed_field
    @property
    def boundary_pages(self) -> list[int]:
        """First page of each document: the exact answer for bundle splitting."""
        return [d.pages[0].page_number for d in self.documents]

    @model_validator(mode="after")
    def _pages_run_in_order(self) -> GroundTruthPacket:
        numbers = [p.page_number for d in self.documents for p in d.pages]
        if numbers != list(range(1, len(numbers) + 1)):
            raise ValueError("pages must run 1..N across documents, in order")
        if len({d.sub_doc_id for d in self.documents}) != len(self.documents):
            raise ValueError("sub_doc_id values must be unique")
        for d in self.documents:
            own = {p.page_number for p in d.pages}
            if any(f.page_number not in own for f in d.fields):
                raise ValueError(f"{d.sub_doc_id}: field is on another document's page")
        if any(i.page_number > len(numbers) for i in self.injections):
            raise ValueError("injection is on a page that does not exist")
        return self
