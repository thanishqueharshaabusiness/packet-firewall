# Decisions

One entry per choice. Never rewrite an old entry; add a new one that replaces it.

## D-001: Claude models for extraction and checking
- **Date:** 2026-12-21
- **Choice:** `ANTHROPIC_EXTRACTION_MODEL` defaults to `claude-sonnet-5-6`. `ANTHROPIC_CHECK_MODEL` defaults to `claude-haiku-5-5`.
- **Source:** [Anthropic models overview](https://platform.claude.com/docs/en/models/overview), read 2026-12-21.

| Model | Input / output per million tokens | Role |
|---|---|---|
| `claude-opus-5-6` | $4 / $20 | Rejected as default: twice the price |
| `claude-sonnet-5-6` | $2 / $10 | Extraction |
| `claude-haiku-5-5` | $0.10 / $0.50 (prompts up to 100K tokens) | Second pass |
| `claude-sonnet-4-6` | $3 / $15 | Old default: costs more, lower image resolution |

- **Why:** Sonnet reads images at up to 2,576 px on the long edge; Sonnet 4.6 stops at 1,568 px. That matters for small print. A different, cheaper model for the second pass should make fewer of the same mistakes, so agreement means more.
- **Not proven yet:** Sonnet 5.6 was released on 2026-12-21. We have no accuracy numbers of our own. Phase 1 compares Haiku, Sonnet and Opus on 20 packets, and the result goes in a new entry.
- **API rules to code for:** no `temperature`; no forced `tool_choice`; thinking cannot be turned off; check `stop_reason` for `refusal`, `max_tokens` and `schema_enforcement_failed`.
- **Env gotcha:** `.env.example` leaves these blank. Code must treat an empty string as "not set".

## D-002: PDF renderer is pypdfium2
- **Date:** 2026-12-21
- **Choice:** `pypdfium2` (Apache-2.0 / BSD-3-Clause).
- **Rejected:** PyMuPDF, which is AGPL or paid. AGPL could require anyone building a closed product on our SDK to publish their source.
- **Cost:** a smaller API. We only need rendering, so that is fine. Ship PDFium's licence notices if we bundle it.

## D-003: Action risk is looked up per call, not stored in the session
- **Date:** 2026-12-21
- **Choice:** two sticky taint flags plus a `ToolRegistry` lookup at evaluation time.
- **Rejected:** a sticky `requested_external_action` flag. One held email would then block harmless lookups for the rest of the session.

## D-004: Ground truth lives in `evals/`
- **Date:** 2026-12-21
- **Choice:** `evals/synthetic_packets/ground_truth.py`, importing shared types from `packet_verifier`.
- **Rejected:** putting it in the package. Shipped code could then import the answer key.

## D-005: Python 3.12
- **Date:** 2026-12-21
- **Choice:** pin the workspace to Python 3.12.
- **Why:** current scikit-learn (1.10) needs 3.12 or newer. The machine's default Python is 3.11.

## D-006: Datasets
- **Date:** 2026-12-21
- **Status:** Accepted.
- **RVL-CDIP:** left out of v1. The page sorter trains on synthetic pages only.
- **Rejected:** a subset of RVL-CDIP plus synthetic pages, the original plan. Its licence is unclear, it contains real Social Security numbers, and only 2 of its 16 classes resemble ours.
- **AgentDojo:** evaluation only. Code is MIT.
- **BIPIA:** evaluation only, not committed. Code is MIT; parts of the data are CC BY-SA 4.0, and two tasks must be downloaded from their sources.
- **deepset/prompt-injections:** training. Listed as Apache-2.0, but its card also contains a CC BY 4.0 line. Confirm before publishing.

## D-007: Compress the schedule into a sprint ending December 31, 2026
- **Date:** 2026-12-21
- **Choice:** five phases from Dec 21 to 31. This replaces section 5 of `HOW_THEY_WORK_TOGETHER.md`, which ran to March 7.
- **Rejected:** keeping the March schedule. It assumed code would be written by hand.
- **Cost:** no slack, and three comparisons are dropped. We use RapidOCR and EfficientNet-B0 without testing the alternatives, and the 20-packet model comparison planned in D-001 is not done.
- **Backbone:** EfficientNet-B0 over `microsoft/dit-base`. DiT was pretrained on IIT-CDIP, the collection RVL-CDIP comes from, so it would bring back the source we left out in D-006.

## D-008: Open-source building blocks and a real-world test set
- **Date:** 2026-12-21
- **Reuse:** RapidOCR (Apache-2.0), `timm` EfficientNet-B0 (Apache-2.0), the `anthropic` SDK (Apache-2.0), DeBERTa-v3-small (MIT).
- **Structured outputs:** native `anthropic` SDK. **Rejected:** Instructor (MIT). Version 1.18.0 pins `anthropic==2.3.0` while the current SDK is 2.24.0, and it installs the `openai` package too. The native SDK already returns Pydantic objects.
- **OCR:** RapidOCR. **Rejected:** Docling (MIT). It parses whole documents, and we only need words and boxes.
- **Real-world test set:** CORD (CC BY 4.0), real Indonesian receipts with labelled fields and boxes. Final test only, stored in git-ignored `data/external/`. Credit the authors in the README. This replaces the "no second domain in v1" line in `PACKET_VERIFIER.md` section 8, for testing only.
- **What CORD can show:** whether extraction, boxes and confidence hold up on real scans in another domain. It cannot test bundle splitting, checkboxes or dates. It has been public since 2019, so Claude may have seen it in training.
- **FUNSD: ON HOLD, not in the plan.** Its images come from RVL-CDIP, which D-006 left out, and its terms allow only non-commercial research and education. Its labels are question, answer, header and other, not checkbox states.
- **Sources:** [CORD](https://github.com/clovaai/cord), [FUNSD terms](https://guillaumejaume.github.io/FUNSD/work/), [Instructor on PyPI](https://pypi.org/project/instructor/).

## D-009: Copy small files from other projects, with credit
- **Date:** 2026-12-21
- **Choice:** copy small files from the MIT and Apache-2.0 projects in `REUSE_PLAN.md`, with source, commit, licence and changes stated in each file and in `THIRD_PARTY_NOTICES.md`.
- **Never copied:** forensic_analysis_platform (AGPL-3.0) and AI-Document-Verification-System (no licence). Ideas only.
- **Rejected:** installing them as dependencies. Most have few users and one author, and several fail open.
- **Claims we do not make:** being first or only for taint tracking, the Rule of Two or calibration. Others do each of these.

## D-010: Two schema changes
- **Date:** 2026-12-21
- **`RuleCheckResult.passed` became `status`** (`passed`, `failed`, `not_checked`). **Rejected:** keeping true/false, because a rule that could not run would look like a pass.
- **`ExtractedField.crop_check_agreement` added** (0 to 1, or empty when not measured). It records whether a second look at a zoomed crop agrees. **Rejected:** a fixed cut-off, because the calibrator should learn how much this signal is worth.

## D-011: How the packet generator works
- **Date:** 2026-12-21
- **Boxes come from drawing, not from OCR.** The generator records where it draws each value, then moves the box with the same rotation and skew as the page. **Rejected:** finding boxes with OCR afterwards, which would put OCR mistakes into the answer key.
- **200 dpi US letter pages** (1700 × 2200 pixels): typical fax and scanner resolution. A page then fits Claude's 2,576-pixel image limit without being shrunk much.
- **Three template families.** Families a and b are for training; family c (different fonts, labels and layout) appears only in the benchmark. Hidden instructions also use separate wording and goals for the benchmark.
- **Each document in a packet may use a different family,** because real packets come from different companies.
- **Damage photos are drawn placeholders.** They make that page type unrealistically easy to recognise. Real photos (yours with plates hidden, or CC0) would make the page sorter score more honest.
- **"Human legible" is a rule of thumb,** not a measurement: checkboxes count as unreadable when smudge is at least 0.8; text counts as unreadable when blur is at least 2.4 together with fax noise of at least 0.7.
- **Bulk splits wait for your review.** The generator can make all five splits now, but if the review finds a layout problem, every packet would need regenerating.

## D-012: Orientation is a smaller problem than Day 2 suggested
- **Date:** 2026-12-21
- **Finding:** on clean pages given only a quarter turn, OCR finds 97% of values as received and 99% after turning upright. The Day 2 figure of 15% on turned pages came from damage: the generator only turns pages at its most severe level, so every turned page was also heavily blurred and fax-noised.
- **What fixing orientation is worth:** on damaged pages, OCR recall in the right box rises from 56% to 66%, mostly on upside-down pages (`evals/results/ocr_recall.json`, turn taken from the answer key).
- **Choice:** keep the pre-flight turn-and-level step; it helps and costs about 0.5 s a page.
- **Open:** the generator ties rotation to heavy damage. Real scans can be crisp and upside down. The page sorter training adds random quarter turns to break that link; the generator itself should probably sample rotation separately from damage before the benchmark is final.

## D-013: Page sorter design
- **Date:** 2026-12-21
- **One model, three outputs:** document type, "first page of its document" and quarter-turn rotation, from one EfficientNet-B0. **Rejected:** a separate orientation model, which would double the work for a signal the same features carry.
- **Splitting rule:** a new document starts on page 1, where the type changes, or where the model says "first page". Damage photos are always grouped into one document: one page cannot show where a second set of photos would begin. The rule is declared in `GROUPED_TYPES`, not hidden.
- **Training on Colab, inference with ONNX Runtime:** the library runs the exported `.onnx` file with `onnxruntime`, which RapidOCR already needs, so users never install PyTorch. **Rejected:** shipping PyTorch as a library dependency.
- **Smoke test:** the training script ran end to end on CPU in a temporary environment (PyTorch, timm and ONNX added for that run only, not to the project).
- **Model files are not committed** (`models/` is git-ignored). They will be published as a GitHub release asset.
