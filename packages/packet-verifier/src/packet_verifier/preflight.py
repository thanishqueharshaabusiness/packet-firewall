"""Pre-flight for one page: blur score, quarter-turn and skew correction, and a way back.

OCR works far better on upright pages, but our boxes must be on the page as received
(see BoundingBox). prepare() returns the upright image plus to_original(), which maps a
point on the upright image back to the received page.

The quarter turn comes from outside (the page sorter, or the answer key in tests). Small
skew is measured here with a projection profile: text lines line up best when level.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image

from packet_verifier.schemas import PageQualityMetrics

_UNDO = {
    90: Image.Transpose.ROTATE_270,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_90,
}
PAPER = (250, 250, 247)


def blur_score(image: Image.Image) -> float:
    """Variance of the Laplacian on a grey copy. Lower means blurrier."""
    gray = np.asarray(image.convert("L"), dtype=np.float32)
    return float(cv2.Laplacian(gray, cv2.CV_32F).var())


def estimate_skew(image: Image.Image, max_deg: float = 7.0) -> float:
    """Counter-clockwise tilt of the text in degrees (the angle a scanner added)."""
    small = image.convert("L")
    small.thumbnail((900, 900))
    ink = Image.fromarray(((np.asarray(small) < 140) * 255).astype(np.uint8))
    if np.asarray(ink).mean() < 0.5:  # blank page: nothing to measure
        return 0.0

    def score(angle: float) -> float:
        rows = np.asarray(
            ink.rotate(angle, Image.Resampling.BILINEAR, expand=True), dtype=np.float32
        ).sum(axis=1)
        return float(np.var(rows))

    best = max(np.arange(-max_deg, max_deg + 1e-9, 0.5), key=score)
    best = max(np.arange(best - 0.5, best + 0.5 + 1e-9, 0.1), key=score)
    return round(-float(best), 2)  # rotating by `best` levels the text, so the tilt is -best


def _rotate_point(x: float, y: float, angle: float, old: tuple[int, int], new: tuple[int, int]):
    """Where (x, y) lands after Image.rotate(angle, expand=True)."""
    a = np.deg2rad(angle)
    dx, dy = x - old[0] / 2, y - old[1] / 2
    return new[0] / 2 + dx * np.cos(a) + dy * np.sin(a), new[1] / 2 - dx * np.sin(a) + dy * np.cos(
        a
    )


def _turn_point(x: float, y: float, rotation_deg: int, old: tuple[int, int]):
    """Where (x, y) lands after a counter-clockwise quarter turn of an image of size old."""
    w, h = old
    return {90: (y, w - x), 180: (w - x, h - y), 270: (h - y, x)}[rotation_deg]


@dataclass(frozen=True)
class PreparedPage:
    image: Image.Image  # upright and levelled
    rotation_deg: int  # counter-clockwise turn found on the received page
    skew_deg: float  # counter-clockwise tilt removed after the turn was undone
    original_size: tuple[int, int]
    upright_size: tuple[int, int]  # after undoing the turn, before levelling

    def to_original(self, x: float, y: float) -> tuple[float, float]:
        """Map a pixel position on self.image back to the page as received."""
        if self.skew_deg:
            x, y = _rotate_point(x, y, self.skew_deg, self.image.size, self.upright_size)
        if self.rotation_deg:
            x, y = _turn_point(x, y, self.rotation_deg, self.upright_size)
        return float(x), float(y)


def prepare(image: Image.Image, rotation_deg: int = 0, deskew: bool = True) -> PreparedPage:
    if rotation_deg not in (0, 90, 180, 270):
        raise ValueError("rotation_deg must be 0, 90, 180 or 270")
    image = image.convert("RGB")
    upright = image.transpose(_UNDO[rotation_deg]) if rotation_deg else image
    skew = estimate_skew(upright) if deskew else 0.0
    level = (
        upright.rotate(-skew, Image.Resampling.BICUBIC, expand=True, fillcolor=PAPER)
        if skew
        else upright
    )
    return PreparedPage(level, rotation_deg, skew, image.size, upright.size)


def quality_metrics(
    image: Image.Image, page_number: int, prepared: PreparedPage, chars: int = 0
) -> PageQualityMetrics:
    w, h = image.size
    return PageQualityMetrics(
        page_number=page_number,
        width_px=w,
        height_px=h,
        blur_score=blur_score(image),
        detected_rotation_deg=prepared.rotation_deg,
        skew_deg=max(-45.0, min(45.0, prepared.skew_deg)),
        ocr_char_density=chars / (w * h / 1_000_000),
    )
