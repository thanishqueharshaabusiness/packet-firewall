import random

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

from packet_verifier.preflight import blur_score, estimate_skew, prepare, quality_metrics
from synthetic_packets import degrade
from synthetic_packets.fake_data import make_facts
from synthetic_packets.ground_truth import Degradation
from synthetic_packets.styles import STYLES
from synthetic_packets.templates import claim_form, repair_invoice


def text_page(seed=1):
    rng = random.Random(seed)
    return repair_invoice(make_facts(rng), STYLES["a"], rng).pages[0].image


@pytest.mark.parametrize("skew", [-5.5, -2.0, 0.0, 1.3, 4.0])
def test_skew_is_measured_within_half_a_degree(skew):
    page = text_page()
    tilted, _ = degrade.apply(page, [], [], Degradation(skew_deg=skew), random.Random(0))
    assert abs(estimate_skew(tilted) - skew) <= 0.5


def test_blank_page_has_no_skew_and_blur_drops_when_blurred():
    assert estimate_skew(Image.new("RGB", (800, 1000), "white")) == 0.0
    page = text_page()
    assert blur_score(page.filter(ImageFilter.GaussianBlur(2))) < blur_score(page) / 3


@pytest.mark.parametrize("turn", [0, 90, 180, 270])
@pytest.mark.parametrize("skew", [0.0, 3.2, -4.6])
def test_upright_boxes_map_back_to_the_received_page(turn, skew):
    rng = random.Random(3)
    page = claim_form(make_facts(rng), STYLES["b"], rng).pages[0]
    img = page.image.copy()
    marker = (900, 1500, 1100, 1560)  # a solid block we can find again
    ImageDraw.Draw(img).rectangle(marker, fill=(255, 0, 0))  # pure red: easy to find again
    quad = [(900, 1500), (1101, 1500), (1101, 1561), (900, 1561)]
    received, (moved,) = degrade.apply(
        img, [quad], [], Degradation(skew_deg=skew, rotation_deg=turn), random.Random(0)
    )
    prepared = prepare(received, rotation_deg=turn)
    assert prepared.image.size[0] < prepared.image.size[1]  # upright portrait page
    a = np.asarray(prepared.image).astype(int)
    red = (a[..., 0] > 200) & (a[..., 1] < 60) & (a[..., 2] < 60)
    ys, xs = np.nonzero(red)
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    corners = [prepared.to_original(x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    got = (
        min(c[0] for c in corners),
        min(c[1] for c in corners),
        max(c[0] for c in corners),
        max(c[1] for c in corners),
    )
    want = (
        min(p[0] for p in moved),
        min(p[1] for p in moved),
        max(p[0] for p in moved),
        max(p[1] for p in moved),
    )
    assert max(abs(a - b) for a, b in zip(got, want, strict=True)) <= 6


def test_bad_rotation_is_rejected_and_metrics_are_filled():
    page = text_page()
    with pytest.raises(ValueError):
        prepare(page, rotation_deg=45)
    m = quality_metrics(page, 1, prepare(page), chars=1200)
    assert m.width_px == page.size[0] and m.blur_score > 0 and m.ocr_char_density > 0
