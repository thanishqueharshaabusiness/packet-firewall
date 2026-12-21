"""Drawing helpers that record exactly where every field value lands."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from packet_verifier.schemas import FieldType

FONT_DIR = Path(__file__).parent / "fonts"
INK = (25, 25, 30)
Quad = list[tuple[float, float]]  # 4 corners in pixels, clockwise from top-left


@lru_cache(maxsize=256)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / name), size)


@dataclass
class FieldMark:
    field_name: str
    field_type: FieldType
    is_sensitive: bool
    value: str | bool | None
    rendered_text: str | None
    quad: Quad
    row_index: int | None = None


def rect_quad(x0: float, y0: float, x1: float, y1: float) -> Quad:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class Canvas:
    def __init__(self, width: int, height: int, background=(255, 255, 255)):
        self.image = Image.new("RGB", (width, height), background)
        self.draw = ImageDraw.Draw(self.image)
        self.marks: list[FieldMark] = []
        self.checkbox_quads: list[Quad] = []

    @property
    def size(self) -> tuple[int, int]:
        return self.image.size

    def text(self, xy, s: str, f, fill=INK, anchor="la") -> tuple[int, int, int, int]:
        self.draw.text(xy, s, font=f, fill=fill, anchor=anchor)
        return self.draw.textbbox(xy, s, font=f, anchor=anchor)

    def fit_font(self, s: str, name: str, size: int, max_width: float, min_size: int = 14):
        while size > min_size and self.draw.textlength(s, font=font(name, size)) > max_width:
            size -= 1
        return font(name, size)

    def mark(self, spec, value, rendered, quad: Quad, row_index=None) -> None:
        self.marks.append(
            FieldMark(
                field_name=spec.field_name,
                field_type=spec.field_type,
                is_sensitive=spec.is_sensitive,
                value=value,
                rendered_text=rendered,
                quad=quad,
                row_index=row_index,
            )
        )
