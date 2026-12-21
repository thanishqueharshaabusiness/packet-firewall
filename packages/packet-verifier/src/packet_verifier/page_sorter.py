"""Page sorter: document type, "a new document starts here", and quarter-turn rotation.

Training happens on Colab (evals/training/train_sorter.py) with PyTorch; it exports ONNX,
and this module runs that file with onnxruntime, so the library never needs PyTorch.
preprocess() is shared by training and inference, so both see pages the same way.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from packet_verifier.schemas import PageClassification, SubDocument

DOC_TYPES = ("damage_photo", "driver_id", "insurance_claim_form", "repair_invoice", "tow_slip")
ROTATIONS = (0, 90, 180, 270)
INPUT_SIZE = 384
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)
# Photos of the car are one document however many there are: one page cannot tell where a
# second set of photos would begin. Declared here so the rule is visible, not hidden in code.
GROUPED_TYPES = frozenset({"damage_photo"})


def preprocess(image: Image.Image, size: int = INPUT_SIZE) -> np.ndarray:
    """Grey page, shrunk to fit a white square without stretching, as a (3, size, size) array."""
    gray = image.convert("L")
    gray.thumbnail((size, size), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (size, size), 255)
    canvas.paste(gray, ((size - gray.size[0]) // 2, (size - gray.size[1]) // 2))
    a = np.asarray(canvas, dtype=np.float32)[None] / 255.0
    return ((np.repeat(a, 3, axis=0) - MEAN) / STD).astype(np.float32)


def _softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max(axis=-1, keepdims=True))
    return e / e.sum(axis=-1, keepdims=True)


@dataclass(frozen=True)
class PagePrediction:
    doc_type: str
    type_confidence: float
    first_page_prob: float  # P(this page is the first page of its document)
    rotation_deg: int
    rotation_confidence: float


def decode(
    type_logits: np.ndarray, first_logits: np.ndarray, rot_logits: np.ndarray
) -> list[PagePrediction]:
    tp, rp = _softmax(type_logits), _softmax(rot_logits)
    fp = 1 / (1 + np.exp(-first_logits.reshape(-1)))
    return [
        PagePrediction(
            DOC_TYPES[int(t.argmax())],
            float(t.max()),
            float(f),
            ROTATIONS[int(r.argmax())],
            float(r.max()),
        )
        for t, f, r in zip(tp, fp, rp, strict=True)
    ]


class PageSorter:
    """Runs an exported model. model_dir holds page_sorter.onnx and page_sorter.json."""

    def __init__(self, model_dir: str | Path):
        import onnxruntime as ort

        model_dir = Path(model_dir)
        self.meta = json.loads((model_dir / "page_sorter.json").read_text())
        if tuple(self.meta["doc_types"]) != DOC_TYPES or tuple(self.meta["rotations"]) != ROTATIONS:
            raise ValueError("model was trained with a different label order")
        self.size = int(self.meta["input_size"])
        self.session = ort.InferenceSession(
            str(model_dir / "page_sorter.onnx"), providers=["CPUExecutionProvider"]
        )

    def predict(self, images: list[Image.Image], batch: int = 8) -> list[PagePrediction]:
        out: list[PagePrediction] = []
        for i in range(0, len(images), batch):
            x = np.stack([preprocess(im, self.size) for im in images[i : i + batch]])
            t, f, r = self.session.run(["doc_type", "first_page", "rotation"], {"pixels": x})
            out.extend(decode(t, f, r))
        return out


def split_bundle(preds: list[PagePrediction]) -> tuple[list[PageClassification], list[SubDocument]]:
    """A new document starts on page 1, wherever the type changes, or where the model says a
    page is a first page (except inside a run of grouped types such as photos)."""
    pages: list[PageClassification] = []
    for n, p in enumerate(preds, start=1):
        prev = preds[n - 2] if n > 1 else None
        if prev is None:
            starts, conf = True, 1.0
        elif p.doc_type != prev.doc_type:
            starts, conf = True, p.type_confidence * prev.type_confidence
        elif p.doc_type in GROUPED_TYPES:
            starts, conf = False, p.type_confidence * prev.type_confidence
        else:
            starts = p.first_page_prob >= 0.5
            conf = p.first_page_prob if starts else 1 - p.first_page_prob
        pages.append(
            PageClassification(
                page_number=n,
                doc_type=p.doc_type,
                type_confidence=p.type_confidence,
                starts_new_document=starts,
                boundary_confidence=round(conf, 6),
            )
        )
    docs: list[SubDocument] = []
    for pc in pages:
        if pc.starts_new_document:
            docs.append(
                SubDocument(
                    sub_doc_id=f"doc{len(docs) + 1}",
                    doc_type=pc.doc_type,
                    start_page=pc.page_number,
                    end_page=pc.page_number,
                    split_confidence=pc.boundary_confidence,
                )
            )
        else:
            d = docs[-1]
            docs[-1] = d.model_copy(
                update={
                    "end_page": pc.page_number,
                    "split_confidence": min(d.split_confidence, pc.boundary_confidence),
                }
            )
    return pages, docs
