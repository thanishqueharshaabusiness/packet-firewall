from datetime import date
from decimal import Decimal

import pytest

from packet_verifier.rules.normalize import (
    norm_id,
    norm_name,
    parse_date,
    parse_money,
    vin_check_digit_ok,
)


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("$1,234.50", "1234.50"),
        ("1,234.50", "1234.50"),
        ("USD 1234.50", "1234.50"),
        ("1234.5", "1234.50"),
        ("$0.99", "0.99"),
        ("98", "98.00"),
    ],
)
def test_money_formats(text, value):
    assert parse_money(text) == Decimal(value)


@pytest.mark.parametrize("text", [None, "", "12,34.50", "$1.234,50", "twelve", "1 234.50", "$"])
def test_money_rejects_unclear_values(text):
    assert parse_money(text) is None


@pytest.mark.parametrize(
    "text",
    ["2026-03-04", "03/04/2026", "Mar 04, 2026", "March 4, 2026", "04-MAR-2026", "04 Mar 2026"],
)
def test_date_formats(text):
    assert parse_date(text) == date(2026, 3, 4)


@pytest.mark.parametrize("text", [None, "2026-02-30", "13/45/2026", "soon", "2026/03/04x"])
def test_date_rejects_impossible_dates(text):
    assert parse_date(text) is None


def test_names_and_ids():
    assert norm_name("Inés  Ferreira") == norm_name("INES FERREIRA") == "ines ferreira"
    assert norm_name("  ") is None
    assert norm_id("clm-1234 5678") == "CLM12345678"
    assert norm_id(None) is None


def test_vin_check_digit():
    assert vin_check_digit_ok("1M8GDM9AXKP042788") is True  # standard published example
    assert vin_check_digit_ok("1M8GDM9A1KP042788") is False
    assert vin_check_digit_ok("1M8GDM9AXKP04278") is None  # 16 characters
    assert vin_check_digit_ok("1M8GDM9AXKPO42788") is None  # contains O
