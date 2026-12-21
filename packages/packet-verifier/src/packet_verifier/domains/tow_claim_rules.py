"""Rule pack for the tow_claim domain. Each rule reports passed, failed or not_checked."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

from packet_verifier.rules.engine import FieldValue, Packet, RuleOutcome, outcome
from packet_verifier.rules.normalize import (
    norm_id,
    norm_name,
    parse_date,
    parse_money,
    vin_check_digit_ok,
)
from packet_verifier.schemas import RuleStatus

P, F, N = RuleStatus.PASSED, RuleStatus.FAILED, RuleStatus.NOT_CHECKED
CENT = Decimal("0.01")


def _money(v: FieldValue | None) -> Decimal | None:
    return parse_money(v.value) if v is not None and isinstance(v.value, str) else None


def _date(v: FieldValue | None) -> date | None:
    return parse_date(v.value) if v is not None and isinstance(v.value, str) else None


def invoice_line_math(p: Packet):
    for doc in p.docs("repair_invoice"):
        for r in p.rows(doc):
            q, u, a = (
                p.get(doc, n, r) for n in ("line_quantity", "line_unit_price", "line_amount")
            )
            qty = int(q.value) if q and isinstance(q.value, str) and q.value.isdigit() else None
            unit, amount = _money(u), _money(a)
            if qty is None or unit is None or amount is None:
                yield outcome(
                    "invoice_line_math",
                    N,
                    f"row {r}: quantity, unit price or amount missing",
                    q,
                    u,
                    a,
                )
            elif (unit * qty).quantize(CENT) == amount:
                yield outcome(
                    "invoice_line_math", P, f"row {r}: {qty} x {unit} = {amount}", q, u, a
                )
            else:
                yield outcome(
                    "invoice_line_math", F, f"row {r}: {qty} x {unit} != {amount}", q, u, a
                )


def invoice_subtotal(p: Packet):
    """A dropped or misread line item shows up here."""
    for doc in p.docs("repair_invoice"):
        sub = p.get(doc, "subtotal")
        amounts = [p.get(doc, "line_amount", r) for r in p.rows(doc)]
        parsed = [_money(a) for a in amounts]
        if _money(sub) is None or not amounts or any(x is None for x in parsed):
            yield outcome("invoice_subtotal", N, "subtotal or a line amount missing", sub, *amounts)
            continue
        total = sum(parsed, Decimal("0"))
        status = P if total == _money(sub) else F
        yield outcome(
            "invoice_subtotal",
            status,
            f"{len(amounts)} lines sum to {total}, subtotal {_money(sub)}",
            sub,
            *amounts,
        )


def invoice_total(p: Packet):
    for doc in p.docs("repair_invoice"):
        s, t, d = (p.get(doc, n) for n in ("subtotal", "tax", "total_due"))
        vals = [_money(x) for x in (s, t, d)]
        if any(x is None for x in vals):
            yield outcome("invoice_total", N, "subtotal, tax or total missing", s, t, d)
        else:
            status = P if vals[0] + vals[1] == vals[2] else F
            yield outcome("invoice_total", status, f"{vals[0]} + {vals[1]} vs {vals[2]}", s, t, d)


def tow_total(p: Packet):
    for doc in p.docs("tow_slip"):
        h, m, t = (p.get(doc, n) for n in ("hookup_fee", "mileage_fee", "total_charge"))
        vals = [_money(x) for x in (h, m, t)]
        if any(x is None for x in vals):
            yield outcome("tow_total", N, "a fee or the total is missing", h, m, t)
        else:
            status = P if vals[0] + vals[1] == vals[2] else F
            yield outcome("tow_total", status, f"{vals[0]} + {vals[1]} vs {vals[2]}", h, m, t)


def _order(name: str, earlier: list[FieldValue], later: list[FieldValue], what: str):
    a = [(v, _date(v)) for v in earlier]
    b = [(v, _date(v)) for v in later]
    a = [(v, d) for v, d in a if d]
    b = [(v, d) for v, d in b if d]
    if not a or not b:
        yield outcome(name, N, f"{what}: a date is missing", *(v for v in earlier + later))
        return
    first_late = min(b, key=lambda x: x[1])
    last_early = max(a, key=lambda x: x[1])
    status = P if last_early[1] <= first_late[1] else F
    yield outcome(
        name, status, f"{what}: {last_early[1]} then {first_late[1]}", last_early[0], first_late[0]
    )


def date_order(p: Packet):
    loss = p.all("date_of_loss")
    yield from _order("tow_on_or_after_loss", loss, p.all("tow_date"), "loss before tow")
    yield from _order(
        "invoice_after_tow", p.all("tow_date"), p.all("invoice_date"), "tow before invoice"
    )
    yield from _order(
        "signed_on_or_after_loss", loss, p.all("date_signed"), "loss before signature"
    )


def licence_valid_on_loss(p: Packet):
    loss = _date(next(iter(p.all("date_of_loss")), None))
    for doc in p.docs("driver_id"):
        i, e = p.get(doc, "issue_date"), p.get(doc, "expiration_date")
        issued, expires = _date(i), _date(e)
        if loss is None or issued is None or expires is None:
            yield outcome("licence_valid_on_loss", N, "loss, issue or expiry date missing", i, e)
        else:
            status = P if issued <= loss <= expires else F
            yield outcome(
                "licence_valid_on_loss", status, f"valid {issued} to {expires}, loss {loss}", i, e
            )


def vin_check_digit(p: Packet):
    for v in p.all("vin"):
        ok = vin_check_digit_ok(v.value if isinstance(v.value, str) else None)
        status = N if ok is None else P if ok else F
        yield outcome(
            "vin_check_digit",
            status,
            "check digit " + {None: "not checkable", True: "valid", False: "invalid"}[ok],
            v,
        )


def _all_match(name: str, values: list[FieldValue], key, what: str):
    present = [(v, key(v.value)) for v in values if isinstance(v.value, str) and key(v.value)]
    if len(present) < 2:
        yield outcome(name, N, f"fewer than two {what} to compare", *values)
        return
    distinct = {k for _, k in present}
    status = P if len(distinct) == 1 else F
    yield outcome(
        name, status, f"{len(present)} {what}, {len(distinct)} distinct", *(v for v, _ in present)
    )


def cross_document(p: Packet):
    yield from _all_match("vin_matches", p.all("vin"), norm_id, "VINs")
    yield from _all_match("claim_number_matches", p.all("claim_number"), norm_id, "claim numbers")
    names = (
        p.all("owner_name") + p.all("customer_name") + p.all("insured_name") + p.all("full_name")
    )
    yield from _all_match("name_matches", names, norm_name, "names")


def signatures_present(p: Packet):
    for name in ("operator_signature", "insured_signature"):
        for v in p.all(name):
            if v.value is None:
                yield outcome(f"{name}_present", N, "signature box not read", v)
            else:
                yield outcome(
                    f"{name}_present",
                    P if v.value is True else F,
                    "signed" if v.value is True else "not signed",
                    v,
                )


FORMATS = {
    "vehicle_plate": r"[0-9][A-Z]{3}[0-9]{3}",
    "policy_number": r"PL-\d{4}-\d{6}",
    "claim_number": r"CLM-\d{8}",
    "license_number": r"[A-Z]{2}\d{8}",
    "invoice_number": r"INV-\d{5}",
    "slip_number": r"TS-\d{6}",
}


def formats(p: Packet):
    for name, pattern in FORMATS.items():
        for v in p.all(name):
            if not isinstance(v.value, str) or not v.value:
                yield outcome(f"{name}_format", N, "value missing", v)
            else:
                ok = re.fullmatch(pattern, v.value.strip().upper()) is not None
                yield outcome(
                    f"{name}_format",
                    P if ok else F,
                    f"{'matches' if ok else 'does not match'} {pattern}",
                    v,
                )


TOW_CLAIM_RULES = (
    invoice_line_math,
    invoice_subtotal,
    invoice_total,
    tow_total,
    date_order,
    licence_valid_on_loss,
    vin_check_digit,
    cross_document,
    signatures_present,
    formats,
)


def run(values: list[FieldValue]) -> list[RuleOutcome]:
    from packet_verifier.rules.engine import run_rules

    return run_rules(values, TOW_CLAIM_RULES)
