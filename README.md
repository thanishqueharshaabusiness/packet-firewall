# Packet Verifier & Agent Firewall

AI can read messy document bundles, but it can't tell you when it read something wrong, and an AI agent can be tricked by instructions hidden inside the documents it reads. This project builds a trust and control layer for both problems, starting with auto insurance claims after a tow.

- **Packet Verifier** reads a bundle of scans, faxes and phone photos. It links every extracted value to a box on the page, checks it with deterministic rules, and gives each value a calibrated confidence score, so people only review the fields that are probably wrong.
- **Agent Firewall** screens the text an agent reads for hidden instructions and enforces a deterministic "Rule of Two" permission gate outside the model: an agent that has seen untrusted input **and** sensitive data can't take an outside action without a human.

## How it works

```text
Messy bundle → render pages → sort pages and find where documents start
             → OCR words with boxes → extract fields with an LLM, citing OCR words
             → rule checks → confidence calibrator → review queue for risky fields
                                                   ↓
             Agent Firewall: taint tracking + injection classifier + Rule of Two gate
```

All test data is synthetic. A generator draws fake tow claim packets (tow slip, damage photos, repair invoice, claim form with checkboxes, driver ID marked SAMPLE), damages them with rotation, skew, blur, JPEG compression, fax noise and smudged checkboxes, and records the exact answer for every value, box and page boundary.

## Status

| Phase | Dates | State |
|---|---|---|
| 1. Workspace, packet generator, OCR | Dec 21–22 | **Done** |
| 2. Page sorter, LLM extraction, rule checks | Dec 23–24 | Next |
| 3. Confidence calibrator and benchmark | Dec 25–26 | Planned |
| 4. Agent Firewall | Dec 27–28 | Planned |
| 5. MCP server, web sandbox, launch | Dec 29–31 | Planned |

First measurements ([`evals/results/ocr_recall.json`](evals/results/ocr_recall.json), synthetic pages): local OCR finds 99% of values inside their true box on clean pages and 56% on damaged ones. Turning damaged pages upright before OCR raises that to 66%. On clean pages a quarter turn alone barely matters (97% as received, 99% upright), so heavy blur and fax noise do most of the damage. No other results exist yet, and none will be published until they are measured.

## Built with

| Area | Tools |
|---|---|
| Language and packaging | Python 3.12, uv, ruff, pytest, GitHub Actions |
| Schemas | Pydantic |
| Pages and OCR | pypdfium2, RapidOCR (ONNX Runtime), Pillow, NumPy |
| Extraction (Phase 2) | Anthropic API with structured outputs |
| Models (Phases 2–4) | PyTorch (EfficientNet-B0 page sorter, MLP calibrator), scikit-learn, DeBERTa-v3-small |
| Interfaces (Phase 5) | MCP server, FastAPI, Next.js |

Coding tools such as Claude Code, Cursor and Codex were used to help write the code.

## Quick start

```bash
uv sync --all-packages
uv run pytest -q
uv run python -m synthetic_packets.review          # 20 damaged packets with every true box drawn on
uv run python -m synthetic_packets.generate --split benchmark --count 50
```

## Repository layout

```text
packages/packet-verifier/   library: schemas, rendering, OCR (more in Phase 2)
packages/agent-firewall/    library: schemas (policy engine in Phase 4)
evals/synthetic_packets/    packet generator, answer keys, review and OCR recall tools
evals/results/              measured results
docs/                       product docs, plan, architecture, decisions, session log
tests/                      tests for schemas, generator, rendering and OCR
```

## Data and licences

Generated data is never committed; the same seeds rebuild it exactly. Fonts and dependencies are listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md). Choices and their reasons are logged in [`docs/decisions.md`](docs/decisions.md).
