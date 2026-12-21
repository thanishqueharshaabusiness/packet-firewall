"""Fake but internally consistent facts for one tow claim.

Everything here is invented. Phone numbers use the 555-01xx range reserved for fiction,
e-mail domains use the reserved .example suffix, the state is fictional, and VINs start
with 0, a region code no real manufacturer is assigned.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

FIRST = [
    "Avery",
    "Jordan",
    "Rosa",
    "Malik",
    "Priya",
    "Tomas",
    "Lena",
    "Dmitri",
    "Keiko",
    "Omar",
    "Grace",
    "Hector",
    "Ines",
    "Wen",
    "Farah",
    "Callum",
    "Noor",
    "Elena",
    "Kwame",
    "Sofia",
]
LAST = [
    "Marlowe",
    "Okafor",
    "Lindqvist",
    "Brennan",
    "Castillo",
    "Hargrove",
    "Nakamura",
    "Pell",
    "Duarte",
    "Whitcombe",
    "Asante",
    "Kowalczyk",
    "Ferreira",
    "Albright",
    "Sato",
    "Mensah",
]
STREETS = [
    "Juniper",
    "Harbor View",
    "Old Mill",
    "Quarry",
    "Bellwether",
    "Cedar Hollow",
    "Lantern",
    "Foxglove",
    "Ridgeback",
    "Saltmarsh",
    "Copperfield",
    "Wren",
]
SUFFIX = ["St", "Ave", "Rd", "Ln", "Dr", "Way"]
CITIES = ["Brookhaven", "Lakemoor", "Ashby Falls", "Port Delling", "Garnet Ridge", "Millbrook"]
STATE, STATE_NAME = "NL", "NORTHLAND"
MAKES = [
    ("Toyota", "Corolla"),
    ("Ford", "Escape"),
    ("Honda", "Civic"),
    ("Subaru", "Outback"),
    ("Hyundai", "Elantra"),
    ("Chevrolet", "Malibu"),
    ("Kia", "Sorento"),
    ("Mazda", "CX-5"),
]
COLORS = ["Silver", "Blue", "Black", "White", "Red", "Gray", "Green"]
PARTS = [
    "Front bumper cover",
    "Headlamp assembly LH",
    "Headlamp assembly RH",
    "Hood panel",
    "Radiator support",
    "Fender liner",
    "Grille assembly",
    "Condenser",
    "Bumper absorber",
    "Paint & materials",
    "Body labor",
    "Refinish labor",
    "Frame straightening",
    "Wheel alignment",
    "Coolant recharge",
    "Parking sensor",
    "Fog lamp bezel",
    "Retainer clips (pack)",
    "Hood hinge LH",
    "Hood hinge RH",
    "Latch assembly",
    "Washer reservoir",
    "Air intake duct",
    "Splash shield",
    "Bumper reinforcement",
    "License plate bracket",
    "Emblem",
    "Upper tie bar",
    "Horn assembly",
    "Cooling fan",
    "A/C recharge",
    "Scan tool diagnostics",
    "Corrosion protection",
    "Seam sealer",
    "Hazardous waste disposal",
    "Tow-in handling",
    "Storage (days)",
]

VIN_CHARS = "0123456789ABCDEFGHJKLMNPRSTUVWXYZ"  # no I, O or Q
_VIN_VALUES = dict(zip("ABCDEFGH", range(1, 9), strict=True))
_VIN_VALUES |= dict(zip("JKLMN", range(1, 6), strict=True)) | {"P": 7, "R": 9}
_VIN_VALUES |= dict(zip("STUVWXYZ", range(2, 10), strict=True))
_VIN_WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]

CENT = Decimal("0.01")


def money(value: Decimal) -> str:
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def vin(rng: random.Random) -> str:
    """A 17-character VIN with a valid check digit, starting with unassigned region 0."""
    chars = ["0"] + [rng.choice(VIN_CHARS) for _ in range(16)]
    chars[8] = "0"
    total = sum(
        (int(c) if c.isdigit() else _VIN_VALUES[c]) * w
        for c, w in zip(chars, _VIN_WEIGHTS, strict=True)
    )
    check = total % 11
    chars[8] = "X" if check == 10 else str(check)
    return "".join(chars)


def _digits(rng, n):
    return "".join(rng.choice("0123456789") for _ in range(n))


def _letters(rng, n):
    return "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(n))


def _person(rng):
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def _address(rng):
    return (
        f"{rng.randint(12, 9899)} {rng.choice(STREETS)} {rng.choice(SUFFIX)}, "
        f"{rng.choice(CITIES)}, {STATE} {_digits(rng, 5)}"
    )


@dataclass
class LineItem:
    description: str
    quantity: int
    unit_price: Decimal

    @property
    def amount(self) -> Decimal:
        return (self.unit_price * self.quantity).quantize(CENT)


@dataclass
class Tow:
    slip_number: str
    tow_date: date
    company: str
    pickup: str
    dropoff: str
    hookup_fee: Decimal
    mileage_fee: Decimal
    signed: bool

    @property
    def total(self) -> Decimal:
        return self.hookup_fee + self.mileage_fee


@dataclass
class ClaimFacts:
    owner: str
    owner_address: str
    owner_phone: str | None
    date_of_birth: date
    license_number: str
    license_issued: date
    license_expires: date
    make: str
    model: str
    color: str
    year: int
    vin: str
    plate: str
    policy_number: str
    claim_number: str
    date_of_loss: date
    loss_location: str
    tows: list[Tow]
    shop_name: str
    shop_address: str
    invoice_number: str
    invoice_date: date
    line_items: list[LineItem]
    tax_rate: Decimal
    checkboxes: dict[str, bool]
    insured_signed: bool
    date_signed: date
    extra: dict = field(default_factory=dict)

    @property
    def subtotal(self) -> Decimal:
        return sum((i.amount for i in self.line_items), Decimal("0"))

    @property
    def tax(self) -> Decimal:
        return (self.subtotal * self.tax_rate).quantize(CENT, rounding=ROUND_HALF_UP)

    @property
    def total_due(self) -> Decimal:
        return self.subtotal + self.tax


def make_facts(rng: random.Random, double_tow: bool = False) -> ClaimFacts:
    loss = date(2026, 1, 1) + timedelta(days=rng.randint(0, 330))
    owner = _person(rng)
    dob = date(rng.randint(1950, 2004), rng.randint(1, 12), rng.randint(1, 28))
    issued = loss - timedelta(days=rng.randint(200, 2500))
    make, model = rng.choice(MAKES)
    tow_co = f"{rng.choice(LAST)} Towing & Recovery"
    shop = f"{rng.choice(LAST)} Auto Body"
    shop_addr = _address(rng)
    road = f"{rng.choice(STREETS)} {rng.choice(SUFFIX)}"
    scene = f"{road} at mile {rng.randint(2, 88)}, {rng.choice(CITIES)}"
    yard = f"{tow_co.split()[0]} Storage Yard, {rng.choice(CITIES)}"

    def tow(when, pickup, dropoff):
        miles = rng.randint(3, 45)
        return Tow(
            slip_number=f"TS-{_digits(rng, 6)}",
            tow_date=when,
            company=tow_co,
            pickup=pickup,
            dropoff=dropoff,
            hookup_fee=Decimal(rng.randint(85, 175)),
            mileage_fee=(Decimal(miles) * Decimal(rng.choice(["3.50", "4.25", "5.00"]))).quantize(
                CENT
            ),
            signed=rng.random() > 0.12,
        )

    tows = [tow(loss, scene, shop if not double_tow else yard)]
    if double_tow:
        tows.append(tow(loss + timedelta(days=rng.randint(1, 6)), yard, shop))
    invoice_date = tows[-1].tow_date + timedelta(days=rng.randint(3, 20))
    n_items = (
        rng.randint(22, 34) if rng.random() < 0.2 else rng.randint(4, 16)
    )  # long ones span 2 pages
    items = [
        LineItem(d, rng.choice([1, 1, 1, 2, 3, 4]), Decimal(rng.randint(1800, 98000)) / 100)
        for d in rng.sample(PARTS, n_items)
    ]
    return ClaimFacts(
        owner=owner,
        owner_address=_address(rng),
        owner_phone=None
        if rng.random() < 0.08
        else f"({rng.randint(201, 989)}) 555-01{_digits(rng, 2)}",
        date_of_birth=dob,
        license_number=f"{STATE}{_digits(rng, 8)}",
        license_issued=issued,
        license_expires=issued.replace(year=issued.year + 8),
        make=make,
        model=model,
        color=rng.choice(COLORS),
        year=rng.randint(2009, 2026),
        vin=vin(rng),
        plate=f"{rng.randint(1, 9)}{_letters(rng, 3)}{_digits(rng, 3)}",
        policy_number=f"PL-{_digits(rng, 4)}-{_digits(rng, 6)}",
        claim_number=f"CLM-{_digits(rng, 8)}",
        date_of_loss=loss,
        loss_location=scene,
        tows=tows,
        shop_name=shop,
        shop_address=shop_addr,
        invoice_number=f"INV-{_digits(rng, 5)}",
        invoice_date=invoice_date,
        line_items=items,
        tax_rate=Decimal(rng.choice(["0.0500", "0.0625", "0.0725", "0.0825"])),
        checkboxes={
            "police_report_filed": rng.random() < 0.6,
            "vehicle_drivable": rng.random() < 0.25,
            "other_vehicle_involved": rng.random() < 0.5,
            "injuries_reported": rng.random() < 0.2,
        },
        insured_signed=rng.random() > 0.1,
        date_signed=loss + timedelta(days=rng.randint(0, 10)),
    )
