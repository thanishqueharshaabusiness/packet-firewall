"""Page damage that moves every recorded box with the page.

Order: smudge (on paper) -> skew -> quarter-turn rotation (placement on the scanner) ->
blur (optics) -> fax noise. JPEG compression happens when the page is saved.
rotation_deg is the counter-clockwise turn applied to the page.
"""

from __future__ import annotations

import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from .canvas import Quad
from .ground_truth import Degradation

PAPER = (250, 250, 247)
LEVELS = ("clean", "mild", "moderate", "severe")
LEVEL_WEIGHTS = {
    "train": (0.20, 0.35, 0.30, 0.15),
    "benchmark": (0.05, 0.20, 0.40, 0.35),
    "review": (0.0, 0.25, 0.40, 0.35),
}


def sample(rng: random.Random, level: str, is_photo: bool = False) -> Degradation:
    u = rng.uniform
    if level == "clean":
        return Degradation()
    if level == "mild":
        d = dict(
            skew_deg=u(-1.5, 1.5),
            blur_sigma=u(0, 0.8),
            jpeg_quality=rng.randint(70, 92),
            fax_noise=u(0, 0.2),
            checkbox_smudge=u(0, 0.3),
        )
    elif level == "moderate":
        d = dict(
            rotation_deg=rng.choice([0] * 9 + [180]),
            skew_deg=u(-3.5, 3.5),
            blur_sigma=u(0.6, 1.6),
            jpeg_quality=rng.randint(45, 80),
            fax_noise=u(0.2, 0.5),
            checkbox_smudge=u(0.2, 0.6),
        )
    else:
        d = dict(
            rotation_deg=rng.choices([0, 90, 180, 270], [0.55, 0.15, 0.15, 0.15])[0],
            skew_deg=u(-6, 6),
            blur_sigma=u(1.2, 2.6),
            jpeg_quality=rng.randint(25, 60),
            fax_noise=u(0.4, 0.9),
            checkbox_smudge=u(0.4, 0.95),
        )
    if is_photo:
        d["fax_noise"], d["checkbox_smudge"] = 0.0, 0.0
    return Degradation(**{k: round(v, 3) if isinstance(v, float) else v for k, v in d.items()})


def text_legible(d: Degradation) -> bool:
    """Heuristic: could a careful person still read typed text on this page?"""
    return not (d.blur_sigma >= 2.4 and d.fax_noise >= 0.7)


def checkbox_legible(d: Degradation) -> bool:
    return d.checkbox_smudge < 0.8 and text_legible(d)


def _bounds(q: Quad) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in q], [p[1] for p in q]
    return min(xs), min(ys), max(xs), max(ys)


def _smudge(img: Image.Image, quads: list[Quad], level: float, rng: random.Random) -> Image.Image:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for q in quads:
        x0, y0, x1, y1 = _bounds(q)
        w, h = x1 - x0, y1 - y0
        cx, cy = rng.uniform(x0, x1), rng.uniform(y0, y1)
        r = min(w, h) * rng.uniform(0.55, 0.85)  # roughly one box wide, not the whole row
        rx, ry = r * rng.uniform(1.0, 1.6), r * rng.uniform(0.8, 1.1)
        alpha = int(255 * 0.95 * level * rng.uniform(0.85, 1.0))
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(85, 78, 70, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(4))
    out = img.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


def rotate_point(x, y, angle_deg, old_size, new_size):
    """Where (x, y) lands after Image.rotate(angle, expand=True). Continuous pixel coords."""
    a = np.deg2rad(angle_deg)
    (w, h), (nw, nh) = old_size, new_size
    dx, dy = x - w / 2, y - h / 2
    return (nw / 2 + dx * np.cos(a) + dy * np.sin(a), nh / 2 - dx * np.sin(a) + dy * np.cos(a))


def turn_point(x, y, rotation_deg, old_size):
    w, h = old_size
    return {90: (y, w - x), 180: (w - x, h - y), 270: (h - y, x)}[rotation_deg]


_TURNS = {
    90: Image.Transpose.ROTATE_90,
    180: Image.Transpose.ROTATE_180,
    270: Image.Transpose.ROTATE_270,
}


def apply(
    img: Image.Image,
    quads: list[Quad],
    checkbox_quads: list[Quad],
    d: Degradation,
    rng: random.Random,
) -> tuple[Image.Image, list[Quad]]:
    """Damage one page. Returns the new image and every quad moved to match."""
    quads = [list(q) for q in quads]
    if d.checkbox_smudge > 0 and checkbox_quads:
        img = _smudge(img, checkbox_quads, d.checkbox_smudge, rng)
    if d.skew_deg:
        old = img.size
        img = img.rotate(d.skew_deg, Image.Resampling.BICUBIC, expand=True, fillcolor=PAPER)
        quads = [[rotate_point(x, y, d.skew_deg, old, img.size) for x, y in q] for q in quads]
    if d.rotation_deg:
        old = img.size
        img = img.transpose(_TURNS[d.rotation_deg])
        quads = [[turn_point(x, y, d.rotation_deg, old) for x, y in q] for q in quads]
    if d.blur_sigma:
        img = img.filter(ImageFilter.GaussianBlur(d.blur_sigma))
    if d.fax_noise:
        img = _fax(img, d.fax_noise, rng)
    return img, [[(float(x), float(y)) for x, y in q] for q in quads]


def _fax(img: Image.Image, level: float, rng: random.Random) -> Image.Image:
    nrng = np.random.default_rng(rng.randrange(2**32))
    a = np.asarray(img.convert("L"), dtype=np.float32)
    a += nrng.normal(0, 18 * level, a.shape)
    if level > 0.45:  # fax machines send black and white only
        a = np.where(a < 150 + 25 * level, 0.0, 255.0)
    speck = nrng.random(a.shape)
    a[speck < 0.003 * level] = 0
    a[speck > 1 - 0.002 * level] = 255
    for _ in range(int(4 * level)):  # thin, partial streaks from a dirty scanner bar
        y = int(nrng.integers(0, a.shape[0] - 2))
        x0 = int(nrng.integers(0, a.shape[1] // 2))
        x1 = int(nrng.integers(x0 + a.shape[1] // 5, a.shape[1]))
        a[y, x0:x1] = np.minimum(a[y, x0:x1], 165)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGB")
