"""Draw the five tow claim document types. Every value's exact position is recorded."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFilter

from packet_verifier.domains.tow_claim import TOW_CLAIM
from packet_verifier.schemas import DocumentType

from .canvas import INK, Canvas, FieldMark, font, rect_quad
from .fake_data import ClaimFacts, Tow, money
from .styles import Style, show_date, show_money

PAGE_W, PAGE_H = 1700, 2200  # US letter at 200 dpi
MARGIN = 110
CONTENT_BOTTOM = PAGE_H - 170  # below this: page footer and fine print only
FINE_PRINT_Y = PAGE_H - 125
PHOTO_W, PHOTO_H = 1600, 1200
TYPED = {
    "a": "CourierPrime-Regular.ttf",
    "b": "PT_Sans-Web-Regular.ttf",
    "c": "SpaceMono-Regular.ttf",
}
SPEC = {
    doc: {f.field_name: f for f in fields} for doc, fields in TOW_CLAIM.fields_by_doc_type.items()
}


@dataclass
class DocPages:
    doc_type: DocumentType
    template_id: str
    pages: list[Canvas]


class Form:
    """Lays out label/value pairs in the style's label position and records each value."""

    def __init__(self, cv: Canvas, style: Style, doc: DocumentType, rng: random.Random, value_font):
        self.cv, self.style, self.rng = cv, style, rng
        self.spec = SPEC[doc.value]
        self.value_font = value_font
        self.y = MARGIN
        self.x0, self.width = MARGIN, PAGE_W - 2 * MARGIN

    # ---- primitives -------------------------------------------------------------------------
    def label(self, name: str) -> str:
        return self.style.labels.get(name, name.replace("_", " ").capitalize())

    def value(self, name, value, rendered, x, y, max_w, size=34, row_index=None, anchor="la"):
        """Draw one value (or leave it blank) and record where it is."""
        spec = self.spec[name]
        if rendered is None:  # left blank on the form: the answer area is the truth location
            self.cv.mark(
                spec, None, None, rect_quad(x, y, x + min(max_w, 320), y + size), row_index
            )
            return
        f = self.cv.fit_font(rendered, self.value_font, size, max_w)
        bbox = self.cv.text((x, y), rendered, f, anchor=anchor)
        pad = 2
        self.cv.mark(
            spec,
            value,
            rendered,
            rect_quad(bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad),
            row_index,
        )

    def checkbox(self, name: str, checked: bool, x: int, y: int, max_w: int) -> None:
        lf = font(self.style.label_font, 26)
        draw = self.cv.draw
        if self.style.checkbox_style == "single":
            draw.rectangle((x, y, x + 30, y + 30), outline=INK, width=3)
            if checked:
                self._tick(x, y, 30)
            self.cv.text((x + 44, y + 1), self.label(name), lf)
            quad = rect_quad(x - 2, y - 2, x + 32, y + 32)
        else:
            self.cv.text((x, y + 1), self.label(name), lf)
            bx = x + max(int(draw.textlength(self.label(name), font=lf)) + 24, int(max_w * 0.62))
            for i, word in enumerate(("Yes", "No")):
                sx = bx + i * 120
                draw.rectangle((sx, y, sx + 28, y + 28), outline=INK, width=3)
                self.cv.text((sx + 36, y + 1), word, lf)
                if checked == (i == 0):
                    self._tick(sx, y, 28)
            quad = rect_quad(bx - 2, y - 2, bx + 120 + 36 + 40, y + 32)
        self.cv.checkbox_quads.append(quad)
        self.cv.mark(self.spec[name], checked, "X" if checked else "", quad)

    def _tick(self, x, y, s):
        w = 4 + self.rng.randint(0, 2)
        j = lambda: self.rng.randint(-3, 3)  # noqa: E731
        if self.rng.random() < 0.5:
            self.cv.draw.line((x + 4 + j(), y + 4 + j(), x + s - 4 + j(), y + s - 4 + j()), INK, w)
            self.cv.draw.line((x + s - 4 + j(), y + 4 + j(), x + 4 + j(), y + s - 4 + j()), INK, w)
        else:
            pts = [
                (x + 4 + j(), y + s // 2 + j()),
                (x + s // 2.5, y + s - 4),
                (x + s + 6, y - 6 + j()),
            ]
            self.cv.draw.line(pts, INK, w, joint="curve")

    def signature(self, name: str, signed: bool, x: int, y: int, width: int = 440) -> None:
        lf = font(self.style.label_font, 24)
        line_y = y + 70
        self.cv.draw.line((x, line_y, x + width, line_y), INK, 2)
        self.cv.text((x, line_y + 8), self.label(name), lf)
        if signed:
            pts, px = [], x + 20
            while px < x + width * self.rng.uniform(0.55, 0.9):
                pts.append((px, line_y - 12 - self.rng.randint(0, 48)))
                px += self.rng.randint(14, 34)
            self.cv.draw.line(pts, (20, 30, 90), 3, joint="curve")
        quad = rect_quad(x, line_y - 72, x + width, line_y + 4)
        self.cv.checkbox_quads.append(quad)
        self.cv.mark(self.spec[name], signed, "signed" if signed else "", quad)

    # ---- rows ---------------------------------------------------------------------------------
    def row(self, items: list[tuple], cols: int | None = None) -> None:
        """items: (name, value, rendered) for text, or (name, bool, 'checkbox'|'signature')."""
        cols = cols or len(items)
        cw = self.width // cols
        pos = self.style.label_position
        heights = {"left": 64, "above": 96, "boxed": 100}
        lf = font(self.style.label_font, {"left": 26, "above": 22, "boxed": 19}[pos])
        for i, (name, value, rendered) in enumerate(items):
            x = self.x0 + i * cw
            if rendered in ("checkbox", "signature"):
                if rendered == "checkbox":
                    self.checkbox(name, value, x, self.y + 10, cw - 20)
                else:
                    self.signature(name, value, x, self.y - 10, min(440, cw - 40))
                continue
            label = self.label(name) + (":" if pos == "left" else "")
            if pos == "left":
                lw = int(self.cv.draw.textlength(label, font=lf)) + 18
                self.cv.text((x, self.y + 14), label, lf)
                self.value(name, value, rendered, x + lw, self.y + 6, cw - lw - 24)
            elif pos == "above":
                self.cv.text((x, self.y), label, lf, fill=(90, 90, 95))
                self.value(name, value, rendered, x, self.y + 30, cw - 30)
                self.cv.draw.line((x, self.y + 78, x + cw - 30, self.y + 78), (150, 150, 155), 2)
            else:
                self.cv.draw.rectangle(
                    (x, self.y, x + cw - 12, self.y + 88), outline=(70, 70, 75), width=2
                )
                self.cv.text((x + 9, self.y + 6), label, lf, fill=(70, 70, 75))
                self.value(name, value, rendered, x + 12, self.y + 36, cw - 36, size=32)
        extra = 40 if any(r == "signature" for _, _, r in items) else 0
        self.y += heights[pos] + extra

    def heading(self, text: str, size: int = 30) -> None:
        self.y += 18
        self.cv.text(
            (self.x0, self.y),
            text.upper(),
            font(self.style.label_bold, size),
            fill=self.style.accent,
        )
        self.y += size + 10
        self.cv.draw.line((self.x0, self.y, self.x0 + self.width, self.y), self.style.accent, 3)
        self.y += 22

    def title_block(self, name_field: str | None, name: str, title: str, sub: list[str]) -> None:
        big = font(self.style.label_bold, 50)
        if self.style.family == "b":  # centred header
            cx = PAGE_W // 2
            bbox = self.cv.text((cx, self.y), name, big, anchor="ma")
            self.cv.text((cx, self.y + 64), title, font(self.style.label_font, 34), anchor="ma")
            for i, s in enumerate(sub):
                self.cv.text(
                    (cx, self.y + 112 + 32 * i), s, font(self.style.label_font, 24), anchor="ma"
                )
        else:
            bbox = self.cv.text((self.x0, self.y), name, big)
            self.cv.text(
                (PAGE_W - MARGIN, self.y + 8),
                title,
                font(self.style.label_bold, 38),
                fill=self.style.accent,
                anchor="ra",
            )
            for i, s in enumerate(sub):
                self.cv.text((self.x0, self.y + 70 + 32 * i), s, font(self.style.label_font, 24))
        if name_field:
            self.cv.mark(
                self.spec[name_field],
                name,
                name,
                rect_quad(bbox[0] - 2, bbox[1] - 2, bbox[2] + 2, bbox[3] + 2),
            )
        self.y += 120 + 32 * len(sub)


def _check_fits(form: Form) -> None:
    if form.y > CONTENT_BOTTOM:
        raise RuntimeError(f"layout overflow: y={form.y}")


def footer(cv: Canvas, style: Style, text: str) -> None:
    cv.text(
        (PAGE_W // 2, PAGE_H - 70),
        text,
        font(style.label_font, 20),
        fill=(120, 120, 125),
        anchor="ma",
    )


# ---- documents -------------------------------------------------------------------------------
def tow_slip(facts: ClaimFacts, tow: Tow, style: Style, rng: random.Random) -> DocPages:
    doc = DocumentType.TOW_SLIP
    cv = Canvas(PAGE_W, PAGE_H)
    f = Form(cv, style, doc, rng, style.hand_font)
    f.title_block(
        "tow_company",
        tow.company,
        "TOW SLIP" if style.family != "b" else "Towing Service Ticket",
        [f"24-hour dispatch  ({rng.randint(201, 989)}) 555-01{rng.randint(10, 99)}"],
    )
    d = lambda v: show_date(v, style)  # noqa: E731
    f.row(
        [
            ("slip_number", tow.slip_number, tow.slip_number),
            ("tow_date", tow.tow_date.isoformat(), d(tow.tow_date)),
        ]
    )
    f.heading("Vehicle")
    f.row([("owner_name", facts.owner, facts.owner)])
    f.row([("vehicle_plate", facts.plate, facts.plate), ("vin", facts.vin, facts.vin)])
    lf = font(style.label_font, 24)
    cv.text(
        (f.x0, f.y),
        f"{facts.year} {facts.make} {facts.model}, {facts.color}",
        font(style.hand_font, 30),
    )
    cv.text((f.x0, f.y + 40), "Year / make / model / colour", lf, fill=(110, 110, 115))
    f.y += 90
    f.heading("Tow")
    f.row([("pickup_location", tow.pickup, tow.pickup)])
    f.row([("dropoff_location", tow.dropoff, tow.dropoff)])
    f.heading("Charges")
    m = lambda v: show_money(v, style)  # noqa: E731
    f.row(
        [
            ("hookup_fee", money(tow.hookup_fee), m(tow.hookup_fee)),
            ("mileage_fee", money(tow.mileage_fee), m(tow.mileage_fee)),
        ]
    )
    f.row([("total_charge", money(tow.total), m(tow.total))], cols=2)
    f.y += 30
    f.row([("operator_signature", tow.signed, "signature")], cols=2)
    _check_fits(f)
    footer(
        cv, style, "Vehicle released to the named destination. Storage fees apply after 24 hours."
    )
    return DocPages(doc, f"tow_slip/{style.family}", [cv])


def repair_invoice(facts: ClaimFacts, style: Style, rng: random.Random) -> DocPages:
    doc = DocumentType.REPAIR_INVOICE
    typed = TYPED[style.family]
    pages: list[Canvas] = []
    m = lambda v: show_money(v, style)  # noqa: E731

    def new_page(first: bool):
        cv = Canvas(PAGE_W, PAGE_H)
        f = Form(cv, style, doc, rng, typed)
        pages.append(cv)
        if first:
            f.title_block("shop_name", facts.shop_name, "REPAIR INVOICE", [facts.shop_address])
            f.row(
                [
                    ("invoice_number", facts.invoice_number, facts.invoice_number),
                    (
                        "invoice_date",
                        facts.invoice_date.isoformat(),
                        show_date(facts.invoice_date, style),
                    ),
                    ("claim_number", facts.claim_number, facts.claim_number),
                ]
            )
            f.row([("customer_name", facts.owner, facts.owner), ("vin", facts.vin, facts.vin)])
            cv.text(
                (f.x0, f.y),
                f"{facts.year} {facts.make} {facts.model}  ·  {facts.color}",
                font(typed, 26),
            )
            f.y += 60
        else:
            cv.text(
                (f.x0, f.y),
                f"{facts.shop_name}  —  Invoice {facts.invoice_number} (continued)",
                font(style.label_bold, 30),
            )
            f.y += 80
        return cv, f

    cv, f = new_page(True)
    cols = [f.x0, f.x0 + 840, f.x0 + 1010, f.x0 + f.width]  # description | qty | unit | amount
    row_h = 52
    hf = font(style.label_bold, 26)

    def table_header():
        cv.draw.rectangle((f.x0, f.y, f.x0 + f.width, f.y + 48), fill=(232, 234, 238))
        for text, x, anchor in (
            ("Description", cols[0] + 10, "la"),
            ("Qty", cols[1] + 60, "ma"),
            ("Unit price", cols[2] + 200, "ra"),
            ("Amount", cols[3] - 10, "ra"),
        ):
            cv.text((x, f.y + 10), text, hf, anchor=anchor)
        f.y += 56

    table_header()
    for i, item in enumerate(facts.line_items):
        if f.y + row_h > CONTENT_BOTTOM - 40:
            footer(cv, style, f"Page {len(pages)} — continued on next page")
            cv, f = new_page(False)
            table_header()
        if style.family == "b" and i % 2:
            cv.draw.rectangle(
                (f.x0, f.y - 6, f.x0 + f.width, f.y + row_h - 8), fill=(244, 244, 246)
            )
        y = f.y
        f.value("line_description", item.description, item.description, cols[0] + 10, y, 800, 30, i)
        f.value(
            "line_quantity",
            str(item.quantity),
            str(item.quantity),
            cols[1] + 60,
            y,
            120,
            30,
            i,
            "ma",
        )
        f.value(
            "line_unit_price",
            money(item.unit_price),
            m(item.unit_price),
            cols[2] + 200,
            y,
            260,
            30,
            i,
            "ra",
        )
        f.value(
            "line_amount", money(item.amount), m(item.amount), cols[3] - 10, y, 280, 30, i, "ra"
        )
        if style.family != "b":
            cv.draw.line((f.x0, y + row_h - 8, f.x0 + f.width, y + row_h - 8), (200, 200, 205), 1)
        f.y += row_h
    if f.y + 230 > CONTENT_BOTTOM:
        footer(cv, style, f"Page {len(pages)} — continued on next page")
        cv, f = new_page(False)
    f.y += 30
    lf = font(style.label_bold, 30)
    for name, val in (
        ("subtotal", facts.subtotal),
        ("tax", facts.tax),
        ("total_due", facts.total_due),
    ):
        label = f.label(name) + (f" ({float(facts.tax_rate) * 100:.2f}%)" if name == "tax" else "")
        cv.text((cols[2] - 20, f.y + 4), label, lf, anchor="ra")
        f.value(name, money(val), m(val), cols[3] - 10, f.y, 300, 32, None, "ra")
        f.y += 60
    _check_fits(f)
    footer(cv, style, f"Page {len(pages)} of {len(pages)}  ·  Thank you for your business")
    return DocPages(doc, f"repair_invoice/{style.family}", pages)


def claim_form(facts: ClaimFacts, style: Style, rng: random.Random) -> DocPages:
    doc = DocumentType.INSURANCE_CLAIM_FORM
    cv = Canvas(PAGE_W, PAGE_H)
    f = Form(cv, style, doc, rng, style.hand_font)
    f.title_block(
        None,
        "Harborline Mutual (fictional insurer)",
        "AUTO CLAIM REPORT",
        ["Complete all sections. Attach tow and repair documents."],
    )
    d = lambda v: show_date(v, style)  # noqa: E731
    f.heading("1. Policy")
    f.row(
        [
            ("policy_number", facts.policy_number, facts.policy_number),
            ("claim_number", facts.claim_number, facts.claim_number),
        ]
    )
    f.row(
        [
            ("insured_name", facts.owner, facts.owner),
            ("insured_phone", facts.owner_phone, facts.owner_phone),
        ]
    )
    f.heading("2. Loss")
    f.row(
        [
            ("date_of_loss", facts.date_of_loss.isoformat(), d(facts.date_of_loss)),
            ("vin", facts.vin, facts.vin),
        ]
    )
    f.row([("loss_location", facts.loss_location, facts.loss_location)])
    f.heading("3. Questions")
    for name in (
        "police_report_filed",
        "vehicle_drivable",
        "other_vehicle_involved",
        "injuries_reported",
    ):
        f.row([(name, facts.checkboxes[name], "checkbox")], cols=1)
        f.y -= {"left": 0, "above": 30, "boxed": 34}[style.label_position]
    f.heading("4. Certification")
    para = (
        "I certify that the information on this form is true and complete to the best of my "
        "knowledge. Knowingly giving false information may be a crime."
    )
    tf = font(style.label_font, 25)
    for line in _wrap(cv, para, tf, f.width):
        cv.text((f.x0, f.y), line, tf)
        f.y += 36
    f.y += 30
    f.row(
        [
            ("insured_signature", facts.insured_signed, "signature"),
            ("date_signed", facts.date_signed.isoformat(), d(facts.date_signed)),
        ]
    )
    _check_fits(f)
    footer(cv, style, "Form HM-AC-7 · Synthetic document for testing · Not a real insurer")
    return DocPages(doc, f"insurance_claim_form/{style.family}", [cv])


def driver_id(facts: ClaimFacts, style: Style, rng: random.Random) -> DocPages:
    """A fictional-state licence photocopied onto a letter page, clearly marked SAMPLE."""
    doc = DocumentType.DRIVER_ID
    cv = Canvas(PAGE_W, PAGE_H)
    cw, ch = 1150, 720
    x0, y0 = rng.randint(MARGIN, PAGE_W - MARGIN - cw), rng.randint(MARGIN + 100, 900)
    draw = cv.draw
    draw.rounded_rectangle(
        (x0, y0, x0 + cw, y0 + ch), 36, fill=(236, 240, 246), outline=(90, 90, 95), width=3
    )
    draw.rounded_rectangle((x0, y0, x0 + cw, y0 + 120), 36, fill=style.accent)
    draw.rectangle((x0, y0 + 80, x0 + cw, y0 + 120), fill=style.accent)
    cv.text(
        (x0 + 40, y0 + 22),
        "NORTHLAND  DRIVER LICENSE",
        font(style.label_bold, 46),
        fill=(255, 255, 255),
    )
    cv.text(
        (x0 + cw - 40, y0 + 140),
        "SAMPLE — NOT A REAL ID",
        font(style.label_bold, 30),
        fill=(200, 20, 20),
        anchor="ra",
    )
    # drawn silhouette instead of a face
    px, py = x0 + 40, y0 + 190
    draw.rectangle((px, py, px + 300, py + 380), fill=(205, 210, 218))
    draw.ellipse((px + 90, py + 50, px + 210, py + 180), fill=(150, 155, 165))
    draw.chord((px + 40, py + 190, px + 260, py + 470), 180, 360, fill=(150, 155, 165))
    f = Form(cv, style, doc, rng, style.label_bold)
    lf, vx = font(style.label_font, 24), px + 340
    rows = [
        ("license_number", facts.license_number, facts.license_number),
        ("full_name", facts.owner.upper(), facts.owner.upper()),
        ("address", facts.owner_address.upper(), facts.owner_address.upper()),
        ("date_of_birth", facts.date_of_birth.isoformat(), show_date(facts.date_of_birth, style)),
        ("issue_date", facts.license_issued.isoformat(), show_date(facts.license_issued, style)),
        (
            "expiration_date",
            facts.license_expires.isoformat(),
            show_date(facts.license_expires, style),
        ),
    ]
    y = py
    for name, value, rendered in rows:
        cv.text((vx, y), f.label(name), lf, fill=(110, 30, 30))
        f.value(name, value, rendered, vx, y + 28, x0 + cw - vx - 40, 34)
        y += 82
    _watermark(cv, (x0, y0, x0 + cw, y0 + ch))
    cv.text(
        (PAGE_W // 2, y0 + ch + 60),
        "Copy of driver licence provided by claimant",
        font(style.label_font, 26),
        anchor="ma",
    )
    footer(cv, style, "Synthetic identity document for software testing only")
    return DocPages(doc, f"driver_id/{style.family}", [cv])


def damage_photo(style: Style, rng: random.Random) -> DocPages:
    """A drawn placeholder for a phone photo of a damaged car. It contains no fields."""
    cv = Canvas(PHOTO_W, PHOTO_H)
    draw = cv.draw
    horizon = rng.randint(420, 620)
    for y in range(PHOTO_H):
        if y < horizon:
            c = (150 + y * 60 // horizon, 180 + y * 40 // horizon, 220)
        else:
            g = 90 + (y - horizon) * 50 // (PHOTO_H - horizon)
            c = (g, g, g + 5)
        draw.line((0, y, PHOTO_W, y), fill=c)
    body = tuple(rng.randint(30, 200) for _ in range(3))
    bx, by = rng.randint(150, 400), horizon + rng.randint(-40, 60)
    draw.rounded_rectangle((bx, by, bx + 1000, by + 330), 60, fill=body)
    draw.rounded_rectangle((bx + 200, by - 170, bx + 760, by + 20), 70, fill=body)
    draw.polygon([(bx + 250, by - 140), (bx + 470, by - 140), (bx + 470, by)], fill=(170, 200, 220))
    for wx in (bx + 180, bx + 800):
        draw.ellipse((wx - 95, by + 230, wx + 95, by + 420), fill=(25, 25, 25))
        draw.ellipse((wx - 45, by + 280, wx + 45, by + 370), fill=(150, 150, 150))
    for _ in range(rng.randint(2, 5)):  # dents and scrapes
        cx, cy = bx + rng.randint(40, 960), by + rng.randint(20, 300)
        pts = [(cx + rng.randint(-90, 90), cy + rng.randint(-60, 60)) for _ in range(7)]
        draw.polygon(pts, fill=tuple(max(0, c - 70) for c in body))
        for _ in range(4):
            draw.line(
                (cx, cy, cx + rng.randint(-160, 160), cy + rng.randint(-40, 40)), (210, 210, 210), 2
            )
    cv.image = cv.image.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.2)))
    cv.draw = ImageDraw.Draw(cv.image)
    return DocPages(DocumentType.DAMAGE_PHOTO, f"damage_photo/{style.family}", [cv])


# ---- helpers ---------------------------------------------------------------------------------
def _wrap(cv: Canvas, text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cv.draw.textlength(trial, font=f) > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur]


def _watermark(cv: Canvas, box: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(
        (40, (y1 - y0) // 2 - 70), "SAMPLE", font=font("Lato-Bold.ttf", 190), fill=(200, 30, 30, 38)
    )
    layer = layer.rotate(math.degrees(0.35), expand=False)
    cv.image.paste(layer, (x0, y0), layer)
    cv.draw = ImageDraw.Draw(cv.image)


def fields_on(page: Canvas) -> list[FieldMark]:
    return page.marks
