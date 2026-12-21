"""Turn a PDF bundle into page images with pypdfium2 (Apache-2.0 / BSD-3-Clause, see D-002)."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

DEFAULT_DPI = 200


def render_pdf(path: str | Path, dpi: int = DEFAULT_DPI) -> list[Image.Image]:
    """Render every page as an RGB image at the given resolution."""
    pdf = pdfium.PdfDocument(str(path))
    try:
        return [pdf[i].render(scale=dpi / 72).to_pil().convert("RGB") for i in range(len(pdf))]
    finally:
        pdf.close()
