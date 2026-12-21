# Session Log

Newest entry first. Every session ends with one.

## Template

### YYYY-MM-DD: short title
**Built:** what now works that did not before.
**Files changed:** paths.
**Tests:** command run and its result.
**Three things I should be able to explain:**
1.
2.
3.

---

### 2026-12-21: Days 1–2, workspace, packet generator and OCR
**Built:**
- `uv` workspace on Python 3.12 with three members (`packet-verifier`, `agent-firewall`, `packet-evals`), a lockfile, ruff, pytest and a CI workflow. Git repository created; nothing committed.
- Both approved schema changes (D-010): `RuleCheckResult.status` and `ExtractedField.crop_check_agreement`.
- `packet_verifier/domains/tow_claim.py`: the list of fields for each document type.
- A synthetic packet generator in `evals/synthetic_packets/`: fake but consistent facts, five document types in three template families, page damage that moves the boxes with the page, hidden instructions, and a full answer key per packet. Same seed gives the same packet, byte for byte.
- `packet_verifier/render.py` (pypdfium2) and `packet_verifier/ocr.py` (RapidOCR words, each with an ID and box).
- A review tool that draws every true box on the pages, and the 20-packet review set: `data/generated/review/index.html` (129 pages, 1,780 fields; not committed).

**Measured** (`evals/results/ocr_recall.json`, 6 packets, the same pages clean and then damaged):

| Pages | OCR found the value inside its true box |
|---|---|
| Clean | 99.1% |
| Lightly damaged, upright | 100% |
| Heavily damaged, upright | 89.9% |
| Upside down | 36.6% |
| Turned 90° or 270° | 15.3% |

ID numbers are the weakest field type even on clean pages (94.2%), mostly `0` read as `O`.

**What this means for Phase 2:** fix page orientation before OCR, and expect OCR to glue labels to values (`number:PL-5730-697129`). Grounding must allow for both.

**Files changed:** `pyproject.toml`, `uv.lock`, `.python-version`, `.github/workflows/ci.yml`, `.gitignore`, `codeplan.md` (commands), `THIRD_PARTY_NOTICES.md`, `LICENSES/`, all three `pyproject.toml` files under `packages/` and `evals/`, `packet_verifier/schemas.py`, `packet_verifier/domains/tow_claim.py`, `packet_verifier/render.py`, `packet_verifier/ocr.py`, everything in `evals/synthetic_packets/`, `evals/results/ocr_recall.json`, `tests/`, and `docs/PLAN.md`, `docs/decisions.md` (D-009 to D-011), `docs/REUSE_PLAN.md`.

**Tests:** `uv run pytest -q`: 111 passed. `uv run ruff check .` and `uv run ruff format --check .`: clean.

**Later the same day:** the user approved continuing. Repository published at https://github.com/thanishqueharshaabusiness/packet-firewall (public); first CI run passed. All five splits generated into `data/generated/` (not committed, 2.4 GB, rebuilt from seeds on demand):

| Split | Packets | Pages | Fields | Template families |
|---|---|---|---|---|
| classifier_train | 300 | 1,916 | 29,408 | a, b |
| classifier_val | 50 | 324 | 4,608 | a, b |
| calibrator_train | 250 | 1,629 | 24,960 | a, b |
| calibrator_val | 50 | 322 | 4,972 | a, b |
| benchmark | 50 | 310 | 4,752 | c only |

No seed is shared between splits, and the benchmark shares no template family with training (`evals/results/split_stats.json`).

**Still open:** damage photos are drawn placeholders.

**Three things I should be able to explain:**
1. Why the answer key records where values were drawn instead of asking OCR where they are.
2. How a box follows its page through a skew and a quarter turn, and how the tests prove it to within 3 pixels.
3. Why the benchmark uses a template family, attack wording and attack goals that training never sees.

---

### 2026-12-21: Project setup and design review
**Built:** folder layout, planning docs, schema contracts. No application code.
**Files changed:** `codeplan.md`, `docs/ARCHITECTURE.md`, `docs/PLAN.md`, `docs/decisions.md`, `docs/SESSION_LOG.md`, `docs/REVIEW.md`, `docs/PACKET_VERIFIER.md` (RVL-CDIP line), both `schemas.py` files, `evals/synthetic_packets/ground_truth.py`.
**Also:** compressed `docs/PLAN.md` into a sprint ending Dec 31 (D-007); chose open-source building blocks and CORD as a real-world test (D-008).
**Tests:** temporary schema checks only. The project has no test suite yet.
**Three things I should be able to explain:**
1. Why the agent must not declare the risk level of its own tool call.
2. Why taint flags are sticky but action risk is looked up on every call.
3. Why ground truth is a separate schema that shipped code may not import.
