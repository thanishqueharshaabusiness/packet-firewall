"""Local OCR: every word gets a stable ID and a box, so extracted values can be traced to the page.

Uses RapidOCR (Apache-2.0) with its bundled ONNX models; nothing is downloaded at run time.
Word boxes are switched on (RapidOCR's default is line boxes only).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class OcrWord:
    word_id: str  # "p{page}_w{index}", stable within one OCR run
    page_number: int
    text: str
    confidence: float
    x1: float  # normalized [0, 1], upright envelope of the word
    y1: float
    x2: float
    y2: float
    line_index: int


class OcrEngine:
    """Loads the models once. Not thread-safe; use one engine per process."""

    def __init__(self, threads: int = -1) -> None:
        from rapidocr import RapidOCR  # imported lazily: model loading takes about a second

        self._engine = RapidOCR(
            params={
                "Global.return_word_box": True,
                "Global.log_level": "error",
                "EngineConfig.onnxruntime.intra_op_num_threads": threads,
            }
        )

    def read(self, image: Image.Image, page_number: int) -> list[OcrWord]:
        w, h = image.size
        out = self._engine(np.asarray(image.convert("RGB")))
        if not out.txts:
            return []
        words: list[OcrWord] = []
        for line_index, (line_box, line_text, line_score, line_words) in enumerate(
            zip(out.boxes, out.txts, out.scores, out.word_results, strict=True)
        ):
            pieces = [(t, s, b) for t, s, b in line_words if b is not None and t.strip()]
            if not pieces:  # no word split available: keep the whole line as one word
                pieces = [(line_text, line_score, line_box)]
            for text, score, box in _merge_characters(pieces):
                xs, ys = [p[0] for p in box], [p[1] for p in box]
                words.append(
                    OcrWord(
                        word_id=f"p{page_number}_w{len(words)}",
                        page_number=page_number,
                        text=text,
                        confidence=float(score),
                        x1=max(0.0, min(xs) / w),
                        y1=max(0.0, min(ys) / h),
                        x2=min(1.0, max(xs) / w),
                        y2=min(1.0, max(ys) / h),
                        line_index=line_index,
                    )
                )
        return words


def read_page(
    engine: OcrEngine,
    image: Image.Image,
    page_number: int,
    rotation_deg: int = 0,
    deskew: bool = True,
) -> list[OcrWord]:
    """OCR an upright, levelled copy of the page, with boxes mapped back to the page as received."""
    from packet_verifier.preflight import prepare

    prepared = prepare(image, rotation_deg=rotation_deg, deskew=deskew)
    if not prepared.rotation_deg and not prepared.skew_deg:
        return engine.read(image, page_number)
    pw, ph = prepared.image.size
    ow, oh = prepared.original_size
    out = []
    for w in engine.read(prepared.image, page_number):
        corners = [
            prepared.to_original(x * pw, y * ph)
            for x, y in ((w.x1, w.y1), (w.x2, w.y1), (w.x2, w.y2), (w.x1, w.y2))
        ]
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        out.append(
            OcrWord(
                word_id=w.word_id,
                page_number=page_number,
                text=w.text,
                confidence=w.confidence,
                x1=max(0.0, min(xs) / ow),
                y1=max(0.0, min(ys) / oh),
                x2=min(1.0, max(xs) / ow),
                y2=min(1.0, max(ys) / oh),
                line_index=w.line_index,
            )
        )
    return out


def _merge_characters(pieces):
    """RapidOCR splits Latin text into words, but can return single characters. Join a run of
    touching single characters into one word so IDs like 'CLM-12345678' stay whole."""
    merged = []
    for text, score, box in pieces:
        box = [tuple(map(float, p)) for p in box]
        if merged and len(text) == 1 and len(merged[-1][0]) >= 1 and _touching(merged[-1][2], box):
            t, s, b = merged[-1]
            allx = [p[0] for p in b + box]
            ally = [p[1] for p in b + box]
            env = [
                (min(allx), min(ally)),
                (max(allx), min(ally)),
                (max(allx), max(ally)),
                (min(allx), max(ally)),
            ]
            merged[-1] = (t + text, min(s, score), env)
        else:
            merged.append((text, score, box))
    return merged


def _touching(a, b) -> bool:
    ax2 = max(p[0] for p in a)
    bx1 = min(p[0] for p in b)
    height = max(p[1] for p in a) - min(p[1] for p in a)
    return bx1 - ax2 < 0.35 * max(height, 1.0)
