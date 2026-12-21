"""Turn printed values into comparable ones. Every parser returns None when it is not sure."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_MONEY = re.compile(r"^(?:USD|US\$|\$)?\s*(-?[\d,]*\.?\d+)\s*(?:USD)?$", re.IGNORECASE)
_GROUPED = re.compile(r"^-?\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^-?\d+(?:\.\d+)?$")
_DATE_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d-%b-%Y",
    "%d %b %Y",
)
_VIN_VALUES = {
    **dict(zip("ABCDEFGH", range(1, 9), strict=True)),
    **dict(zip("JKLMN", range(1, 6), strict=True)),
    "P": 7,
    "R": 9,
    **dict(zip("STUVWXYZ", range(2, 10), strict=True)),
}
_VIN_WEIGHTS = (8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2)


def parse_money(text: str | None) -> Decimal | None:
    """'$1,234.50', '1,234.50', 'USD 1234.50' and '1234.5' all give Decimal('1234.50')."""
    if text is None:
        return None
    m = _MONEY.match(text.strip())
    if not m or not _GROUPED.match(m.group(1)):
        return None
    try:
        return Decimal(m.group(1).replace(",", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_date(text: str | None) -> date | None:
    """Accepts the formats our documents use. Ambiguous day/month order is read as US (m/d)."""
    if text is None:
        return None
    s = " ".join(text.strip().split())
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s.title() if "%b" in fmt or "%B" in fmt else s, fmt).date()
        except ValueError:
            continue
    return None


def norm_name(text: str | None) -> str | None:
    """Case, accents, punctuation and spacing ignored: 'Ines  Ferreira' == 'INÉS FERREIRA'."""
    if not text:
        return None
    s = unicodedata.normalize("NFKD", text)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z ]", " ", s.lower())
    return " ".join(s.split()) or None


def norm_id(text: str | None) -> str | None:
    """Upper case with spaces and dashes removed: 'clm-1234 5678' == 'CLM12345678'."""
    if not text:
        return None
    s = re.sub(r"[\s\-]", "", text.upper())
    return s or None


def vin_check_digit_ok(vin: str | None) -> bool | None:
    """True or False for a 17-character VIN; None when it is not a well-formed VIN at all."""
    v = norm_id(vin)
    if v is None or len(v) != 17 or set(v) & set("IOQ") or not v.isalnum():
        return None
    total = sum(
        (int(c) if c.isdigit() else _VIN_VALUES[c]) * w
        for c, w in zip(v, _VIN_WEIGHTS, strict=True)
    )
    check = total % 11
    return v[8] == ("X" if check == 10 else str(check))
