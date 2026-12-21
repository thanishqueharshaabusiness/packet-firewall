# Third-party notices

Rules for anything added here: `docs/REUSE_PLAN.md` section 1 and `docs/decisions.md` D-009.
Every copied file must also name its source, commit, licence and changes in its own header.

## Copied or bundled files

| What | Where in this repo | Source | Licence | Changes |
|---|---|---|---|---|
| PT Sans (Regular, Bold) | `evals/synthetic_packets/fonts/` | [google/fonts](https://github.com/google/fonts/tree/main/ofl/ptsans) | SIL OFL 1.1, `LICENSES/OFL-ptsans.txt` | none |
| Courier Prime (Regular, Bold) | same | [google/fonts](https://github.com/google/fonts/tree/main/ofl/courierprime) | SIL OFL 1.1, `LICENSES/OFL-courierprime.txt` | none |
| Patrick Hand | same | [google/fonts](https://github.com/google/fonts/tree/main/ofl/patrickhand) | SIL OFL 1.1, `LICENSES/OFL-patrickhand.txt` | none |
| Lato (Regular, Bold) | same | [google/fonts](https://github.com/google/fonts/tree/main/ofl/lato) | SIL OFL 1.1, `LICENSES/OFL-lato.txt` | none |
| Space Mono (Regular, Bold) | same | [google/fonts](https://github.com/google/fonts/tree/main/ofl/spacemono) | SIL OFL 1.1, `LICENSES/OFL-spacemono.txt` | none |
| Kalam | same | [google/fonts](https://github.com/google/fonts/tree/main/ofl/kalam) | SIL OFL 1.1, `LICENSES/OFL-kalam.txt` | none |

No code from other projects has been copied yet. The first planned copies (taintgate,
buried-injections, toolwall) arrive in Phase 4.

## Main dependencies (installed, not copied)

| Package | Licence | Used for |
|---|---|---|
| pypdfium2 / PDFium | Apache-2.0 or BSD-3-Clause / BSD-style | rendering PDFs |
| rapidocr, with bundled PP-OCR ONNX models | Apache-2.0 | local OCR |
| onnxruntime | MIT | running the OCR models |
| opencv-python-headless | Apache-2.0 | used by rapidocr |
| Pillow | MIT-CMU | drawing and damaging pages |
| pydantic | MIT | schemas |
| numpy | BSD-3-Clause | image maths |
