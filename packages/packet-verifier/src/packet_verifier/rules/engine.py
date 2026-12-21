"""Run rule checks over extracted values.

Rules see a flat list of FieldValue, so the same rules run on model output, on the
answer key in tests, and on hand-built cases. A rule returns one RuleOutcome per check,
naming the fields it looked at so the result can be attached to each of them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from packet_verifier.schemas import ExtractedField, RuleCheckResult, RuleStatus, SubDocument


@dataclass(frozen=True)
class FieldValue:
    sub_doc_id: str
    doc_type: str
    field_name: str
    value: str | bool | None
    row_index: int | None = None

    @property
    def ref(self) -> tuple[str, str, int | None]:
        return (self.sub_doc_id, self.field_name, self.row_index)


@dataclass(frozen=True)
class RuleOutcome:
    result: RuleCheckResult
    fields: tuple[tuple[str, str, int | None], ...] = field(default_factory=tuple)


Rule = Callable[["Packet"], Iterable[RuleOutcome]]


class Packet:
    """Read-only lookups over the values of one packet."""

    def __init__(self, values: Sequence[FieldValue]):
        self.values = list(values)

    def docs(self, doc_type: str) -> list[str]:
        seen: list[str] = []
        for v in self.values:
            if v.doc_type == doc_type and v.sub_doc_id not in seen:
                seen.append(v.sub_doc_id)
        return seen

    def get(self, sub_doc_id: str, name: str, row: int | None = None) -> FieldValue | None:
        for v in self.values:
            if v.sub_doc_id == sub_doc_id and v.field_name == name and v.row_index == row:
                return v
        return None

    def all(self, name: str, doc_type: str | None = None) -> list[FieldValue]:
        return [
            v
            for v in self.values
            if v.field_name == name and (doc_type is None or v.doc_type == doc_type)
        ]

    def rows(self, sub_doc_id: str) -> list[int]:
        return sorted(
            {
                v.row_index
                for v in self.values
                if v.sub_doc_id == sub_doc_id and v.row_index is not None
            }
        )


def outcome(
    rule_name: str, status: RuleStatus, message: str, *values: FieldValue | None
) -> RuleOutcome:
    refs = tuple(v.ref for v in values if v is not None)
    return RuleOutcome(RuleCheckResult(rule_name=rule_name, status=status, message=message), refs)


def run_rules(values: Sequence[FieldValue], rules: Sequence[Rule]) -> list[RuleOutcome]:
    packet = Packet(values)
    out: list[RuleOutcome] = []
    for rule in rules:
        out.extend(rule(packet))
    return out


def from_extracted(
    fields: Sequence[ExtractedField], sub_documents: Sequence[SubDocument]
) -> list[FieldValue]:
    types = {d.sub_doc_id: d.doc_type for d in sub_documents}
    return [
        FieldValue(f.sub_doc_id, types[f.sub_doc_id], f.field_name, f.value, f.row_index)
        for f in fields
    ]


def attach(
    fields: Sequence[ExtractedField], outcomes: Sequence[RuleOutcome]
) -> list[ExtractedField]:
    """Copy each rule result onto every field it looked at."""
    by_ref: dict[tuple, list[RuleCheckResult]] = {}
    for o in outcomes:
        for ref in o.fields:
            by_ref.setdefault(ref, []).append(o.result)
    return [
        f.model_copy(
            update={
                "rule_checks": [
                    *f.rule_checks,
                    *by_ref.get((f.sub_doc_id, f.field_name, f.row_index), []),
                ]
            }
        )
        for f in fields
    ]
