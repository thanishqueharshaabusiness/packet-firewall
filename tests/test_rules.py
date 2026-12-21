"""Rules pass on the answer key, fail on each planted error, and never pass on missing data."""

import dataclasses
import random

import pytest

from packet_verifier.domains.tow_claim_rules import TOW_CLAIM_RULES, run
from packet_verifier.rules.engine import FieldValue, attach, from_extracted, run_rules
from packet_verifier.schemas import ExtractedField, RuleStatus, SubDocument
from synthetic_packets.fake_data import make_facts
from synthetic_packets.styles import STYLES
from synthetic_packets.templates import claim_form, driver_id, repair_invoice, tow_slip


def truth_values(seed: int, double_tow: bool = False) -> list[FieldValue]:
    """Answer-key values for one packet, built straight from the templates (no page damage)."""
    rng = random.Random(seed)
    facts = make_facts(rng, double_tow=double_tow)
    style = STYLES["a"]
    docs = [
        *(tow_slip(facts, t, style, rng) for t in facts.tows),
        repair_invoice(facts, style, rng),
        claim_form(facts, style, rng),
        driver_id(facts, style, rng),
    ]
    return [
        FieldValue(f"doc{i}", d.doc_type.value, m.field_name, m.value, m.row_index)
        for i, d in enumerate(docs)
        for p in d.pages
        for m in p.marks
    ]


def by_status(outcomes, rule_name):
    return [o.result.status for o in outcomes if o.result.rule_name == rule_name]


def replace(values, name, new, row=None, which=0):
    hits = [i for i, v in enumerate(values) if v.field_name == name and v.row_index == row]
    out = list(values)
    out[hits[which]] = dataclasses.replace(out[hits[which]], value=new)
    return out


@pytest.mark.parametrize("seed", range(40))
def test_answer_key_never_fails_except_real_missing_signatures(seed):
    values = truth_values(seed, double_tow=seed % 3 == 0)
    for o in run(values):
        name, status = o.result.rule_name, o.result.status
        if name.endswith("_signature_present"):
            signed = next(v.value for v in values if v.ref == o.fields[0])
            assert status == (RuleStatus.PASSED if signed else RuleStatus.FAILED)
        elif name == "invoice_after_tow" or name == "tow_on_or_after_loss":
            assert status is RuleStatus.PASSED, o.result
        else:
            assert status is not RuleStatus.FAILED, o.result


def test_every_rule_runs_on_a_full_packet():
    names = {o.result.rule_name for o in run(truth_values(1))}
    for expected in (
        "invoice_line_math",
        "invoice_subtotal",
        "invoice_total",
        "tow_total",
        "tow_on_or_after_loss",
        "invoice_after_tow",
        "signed_on_or_after_loss",
        "licence_valid_on_loss",
        "vin_check_digit",
        "vin_matches",
        "claim_number_matches",
        "name_matches",
        "operator_signature_present",
        "insured_signature_present",
        "vehicle_plate_format",
        "policy_number_format",
    ):
        assert expected in names


def amount(values, name, row=None):
    return next(v.value for v in values if v.field_name == name and v.row_index == row)


@pytest.mark.parametrize(
    ("break_it", "rule"),
    [
        (lambda v: replace(v, "line_amount", "1.00", row=0), "invoice_line_math"),
        (lambda v: [x for x in v if x.row_index != 1], "invoice_subtotal"),  # a dropped row
        (lambda v: replace(v, "total_due", "1.00"), "invoice_total"),
        (lambda v: replace(v, "total_charge", "9999.00"), "tow_total"),
        (lambda v: replace(v, "tow_date", "1999-01-01"), "tow_on_or_after_loss"),
        (lambda v: replace(v, "invoice_date", "1999-01-01"), "invoice_after_tow"),
        (lambda v: replace(v, "expiration_date", "2000-01-01"), "licence_valid_on_loss"),
        (
            lambda v: replace(
                v, "vin", amount(v, "vin")[:-1] + ("A" if amount(v, "vin")[-1] != "A" else "B")
            ),
            "vin_matches",
        ),
        (lambda v: replace(v, "claim_number", "CLM-00000000"), "claim_number_matches"),
        (lambda v: replace(v, "insured_name", "Someone Else"), "name_matches"),
        (lambda v: replace(v, "policy_number", "PL-12-3"), "policy_number_format"),
    ],
)
def test_each_planted_error_fails_its_rule(break_it, rule):
    good = truth_values(4)
    assert RuleStatus.FAILED not in by_status(run(good), rule)
    assert RuleStatus.FAILED in by_status(run(break_it(good)), rule)


def test_misread_vin_character_fails_check_digit():
    v = truth_values(5)
    vin = amount(v, "vin")
    swapped = vin[:3] + ("7" if vin[3] != "7" else "8") + vin[4:]
    assert RuleStatus.FAILED in by_status(run(replace(v, "vin", swapped)), "vin_check_digit")


@pytest.mark.parametrize(
    "name", ["subtotal", "tax", "hookup_fee", "date_of_loss", "issue_date", "insured_signature"]
)
def test_missing_values_are_not_checked_never_passed(name):
    v = replace(truth_values(6), name, None)
    statuses = [o.result.status for o in run(v) if any(ref[1] == name for ref in o.fields)]
    assert statuses, name
    assert RuleStatus.PASSED not in statuses


def test_unparseable_money_is_not_checked():
    v = replace(truth_values(7), "line_unit_price", "1Z.50", row=0)
    assert by_status(run(v), "invoice_line_math")[0] is RuleStatus.NOT_CHECKED


def test_single_document_cannot_match_itself():
    v = [x for x in truth_values(8) if x.doc_type == "repair_invoice"]
    assert by_status(run(v), "claim_number_matches") == [RuleStatus.NOT_CHECKED]


def test_results_attach_to_extracted_fields():
    sub = [
        SubDocument(
            sub_doc_id="d1", doc_type="tow_slip", start_page=1, end_page=1, split_confidence=1
        )
    ]

    def ef(name, value):
        return ExtractedField(
            field_name=name,
            field_type="money",
            sub_doc_id="d1",
            is_sensitive=False,
            value=value,
            calibrated_confidence=0.9,
            needs_human_review=False,
        )

    fields = [ef("hookup_fee", "100.00"), ef("mileage_fee", "20.00"), ef("total_charge", "125.00")]
    attached = attach(fields, run_rules(from_extracted(fields, sub), TOW_CLAIM_RULES))
    assert all(f.rule_checks[0].rule_name == "tow_total" for f in attached)
    assert attached[2].rule_checks[0].status is RuleStatus.FAILED
