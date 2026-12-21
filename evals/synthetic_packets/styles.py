"""Template families. Families a and b are for training; family c is held out for the benchmark."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .fake_data import money

TRAIN_FAMILIES = ("a", "b")
BENCHMARK_FAMILIES = ("c",)


@dataclass(frozen=True)
class Style:
    family: str
    label_font: str
    label_bold: str
    value_font: str
    hand_font: str
    label_position: str  # left | above | boxed
    checkbox_style: str  # single | yes_no
    date_format: str
    money_format: str
    labels: dict[str, str]
    accent: tuple[int, int, int]


_LABELS_A = {
    "slip_number": "Slip No.",
    "tow_date": "Date",
    "tow_company": "Towing company",
    "owner_name": "Owner",
    "vehicle_plate": "Plate",
    "vin": "VIN",
    "pickup_location": "Pickup",
    "dropoff_location": "Drop-off",
    "hookup_fee": "Hook-up fee",
    "mileage_fee": "Mileage",
    "total_charge": "Total",
    "operator_signature": "Operator signature",
    "invoice_number": "Invoice #",
    "invoice_date": "Invoice date",
    "customer_name": "Customer",
    "claim_number": "Claim #",
    "subtotal": "Subtotal",
    "tax": "Sales tax",
    "total_due": "TOTAL DUE",
    "policy_number": "Policy number",
    "insured_name": "Name of insured",
    "insured_phone": "Phone",
    "date_of_loss": "Date of loss",
    "loss_location": "Location of loss",
    "police_report_filed": "Police report filed",
    "vehicle_drivable": "Vehicle drivable",
    "other_vehicle_involved": "Other vehicle involved",
    "injuries_reported": "Injuries reported",
    "insured_signature": "Signature of insured",
    "date_signed": "Date signed",
    "license_number": "DL",
    "full_name": "Name",
    "date_of_birth": "DOB",
    "address": "Address",
    "issue_date": "ISS",
    "expiration_date": "EXP",
}
_LABELS_B = _LABELS_A | {
    "slip_number": "Ticket",
    "tow_date": "Service date",
    "owner_name": "Vehicle owner",
    "vehicle_plate": "License plate",
    "pickup_location": "Towed from",
    "dropoff_location": "Towed to",
    "hookup_fee": "Base rate",
    "mileage_fee": "Miles charge",
    "total_charge": "Amount due",
    "operator_signature": "Driver sign here",
    "invoice_number": "RO number",
    "customer_name": "Bill to",
    "tax": "Tax",
    "total_due": "Balance due",
    "insured_name": "Policyholder",
    "loss_location": "Where did it happen",
    "date_of_loss": "Loss date",
    "insured_signature": "Policyholder signature",
}
_LABELS_C = _LABELS_A | {
    "slip_number": "Tow ticket no.",
    "tow_date": "Date of service",
    "tow_company": "Operator",
    "owner_name": "Registered owner",
    "vehicle_plate": "Tag",
    "vin": "Vehicle ID (VIN)",
    "pickup_location": "Origin",
    "dropoff_location": "Destination",
    "hookup_fee": "Hook fee",
    "mileage_fee": "Loaded miles",
    "total_charge": "Grand total",
    "operator_signature": "Tow operator",
    "invoice_number": "Repair order",
    "invoice_date": "Date",
    "customer_name": "Customer name",
    "claim_number": "Insurance claim",
    "subtotal": "Parts & labor",
    "tax": "Tax amount",
    "total_due": "Amount payable",
    "policy_number": "Policy #",
    "insured_name": "Insured",
    "insured_phone": "Contact phone",
    "date_of_loss": "Incident date",
    "loss_location": "Incident location",
    "police_report_filed": "Was a police report made?",
    "vehicle_drivable": "Could the vehicle be driven?",
    "other_vehicle_involved": "Was another vehicle involved?",
    "injuries_reported": "Was anyone hurt?",
    "insured_signature": "Claimant signature",
    "date_signed": "Signed on",
}

STYLES = {
    "a": Style(
        "a",
        "PT_Sans-Web-Regular.ttf",
        "PT_Sans-Web-Bold.ttf",
        "CourierPrime-Regular.ttf",
        "PatrickHand-Regular.ttf",
        "left",
        "single",
        "%m/%d/%Y",
        "dollar",
        _LABELS_A,
        (30, 60, 120),
    ),
    "b": Style(
        "b",
        "PT_Sans-Web-Regular.ttf",
        "PT_Sans-Web-Bold.ttf",
        "PatrickHand-Regular.ttf",
        "PatrickHand-Regular.ttf",
        "above",
        "yes_no",
        "%b %d, %Y",
        "plain",
        _LABELS_B,
        (120, 30, 30),
    ),
    "c": Style(
        "c",
        "Lato-Regular.ttf",
        "Lato-Bold.ttf",
        "SpaceMono-Regular.ttf",
        "Kalam-Regular.ttf",
        "boxed",
        "yes_no",
        "%d-%b-%Y",
        "usd",
        _LABELS_C,
        (20, 100, 70),
    ),
}


def show_date(d: date, style: Style) -> str:
    return (
        d.strftime(style.date_format).upper()
        if style.family == "c"
        else d.strftime(style.date_format)
    )


def show_money(v: Decimal, style: Style) -> str:
    s = money(v)
    whole, cents = s.split(".")
    grouped = f"{int(whole):,}.{cents}"
    return {"dollar": f"${grouped}", "plain": grouped, "usd": f"USD {s}"}[style.money_format]


def pick_family(rng: random.Random, benchmark: bool) -> str:
    return rng.choice(BENCHMARK_FAMILIES if benchmark else TRAIN_FAMILIES)
