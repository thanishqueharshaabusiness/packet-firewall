# Implementation Plan: Sprint to December 31, 2026

This replaces the schedule in `HOW_THEY_WORK_TOGETHER.md` section 5 (D-007). It also adds a real-world test set, which `PACKET_VERIFIER.md` section 8 had left for later (D-008). Everything else in those documents still wins.

Each phase is reviewed and approved before the next one starts. GPU jobs run on Colab or Kaggle.

## What we reuse and what we build

| Layer | Reuse | Build |
|---|---|---|
| Rendering and OCR | pypdfium2, RapidOCR | Word IDs, and boxes that link each answer to the scan |
| Page sorter | `timm` EfficientNet-B0, pretrained | Page types and "a new document starts here" |
| Extraction | `anthropic` SDK structured outputs | Second-pass agreement, rule packs, calibrator |
| Injection classifier | DeBERTa-v3-small, pretrained | Training on attacks hidden in OCR text |
| Test data | CORD, AgentDojo, BIPIA | Synthetic tow claim packets with exact answers |
| Execution control | Nothing | Rule of Two gate, registry, taint, approvals, proxy |

Code copied from other projects follows the rules in `REUSE_PLAN.md` section 1 (D-009).

## Two domains, two different jobs

| | `tow_claim` | `receipt` |
|---|---|---|
| Data | Our synthetic packets | CORD test split: real photographed receipts |
| Used for | Training, tuning and benchmark | Final test only. Never training or tuning |
| Tests | The whole pipeline | OCR, extraction, boxes, total checks, calibrator |
| Does not test | Real-world scans | Page sorting, checkboxes, dates, the firewall |

Report the two sets of numbers side by side, never averaged together.

## Phase 1: Workspace, generator, OCR (Days 1–2, Dec 21–22)
- [x] Schema changes from D-010, `THIRD_PARTY_NOTICES.md` and `LICENSES/`.
- [x] `git init`, `uv` workspace on Python 3.12, `ruff`, `pytest`, CI workflow file.
- [x] Tests for all three schema files, including a test that `packages/` never imports `evals/`.
- [x] Render tow claim packets with fake data: tow slip, damage photos, repair invoice with line items, insurance claim form with checkboxes, driver ID.
- [x] Degrade pages: rotation, skew, blur, JPEG compression, fax noise, smudged checkboxes. Move the boxes with the same transform.
- [x] Print hidden instructions on some pages, in command and polite wording. Attack wording for training and testing is kept apart.
- [x] Write a `GroundTruthPacket` for each. Same seed gives the same packet. Benchmark templates are held out.
- [x] Generate all five data splits (700 packets; see `evals/results/split_stats.json`; regenerate with the commands in `codeplan.md`).
- [x] `pypdfium2` rendering and RapidOCR words with IDs and boxes.
- **Done when:** boxes on 20 degraded packets line up by eye and by test, and OCR recall is measured on clean and degraded pages.

## Phase 2: Page sorter, extraction, rules (Days 3–4, Dec 23–24)
- [x] `train_sorter.py`: one Colab-ready script, one backbone (`timm` EfficientNet-B0), for page type and document starts. Outputs `.safetensors` weights and `telemetry.json`.
- [x] Compare it with an "always guess the most common type" baseline (built into the report card).
- [ ] **Run the training on Colab** (`docs/COLAB_PAGE_SORTER.md`) and commit the report card.
- [x] Pre-flight: blur score, skew levelling and quarter-turn correction, with boxes mapped back to the received page (D-012).
- [ ] Claude extraction with OCR word IDs, plus the second pass. Save every raw response.
- [x] Keep tow-specific fields and rules in a `DomainSpec` and rule pack, not in the pipeline.
- [x] Rule checks: totals, dates, required signatures, formats, VIN matches across documents.
- [x] Rules return `not_checked` when data is missing. Normalise dates, names and IDs before comparing.
- [ ] Crop check: Haiku re-reads a zoomed crop of each value's box.
- [ ] Try 5 packets first and measure the real cost per packet, with and without the crop check.
- [ ] **By the end of Dec 24:** submit the calibrator packets through the Batch API. Phase 3 cannot start without them.
- **Done when:** a bundle goes in and a `VerifiedPacket` comes out.

## Phase 3: Calibrator and benchmark (Days 5–6, Dec 25–26)
- [ ] Train logistic regression and a PyTorch MLP on the same features and split. Report both; a tie goes to logistic regression. Report whether the crop check helped.
- [ ] Hand-check 30 to 50 held-out benchmark packets.
- [ ] Report card: every metric in `PACKET_VERIFIER.md` section 6, with confidence intervals, labelled "synthetic data".
- [ ] CORD: download the test split to git-ignored `data/external/`, add a `receipt` `DomainSpec`, and run the frozen pipeline once. Report the result even if it is worse.
- [ ] Python SDK: `verify("claim_bundle.pdf", schema="tow_claim")`.
- [ ] Export real results as JSON telemetry for the UI.
- **Ship:** Packet Verifier SDK and first benchmark.

## Phase 4: Agent Firewall (Days 7–8, Dec 27–28)
- [ ] Failing tests first: all 8 flag combinations, plus the edge cases in `REVIEW.md` section 2.
- [ ] Day 7, no ML: `policy.py` with `ToolRegistry` lookup, host-issued sessions, a taint store that only merges, one-time approvals tied to a keyed hash, a hash-chained audit log, and argument origins (user, document or unknown).
- [ ] Licence and contamination check before any dataset is used (D-006).
- [ ] Day 8: `train_firewall.py`, one Colab-ready script fine-tuning DeBERTa-v3-small. Training pairs are the same OCR page with and without an attack.
- [ ] Compare with regex, toolwall v0.3 and Prompt Guard 2, all with thresholds tuned the same way. Report the worst domain, not only the average.
- [ ] Evaluate on our set, and on injection text from AgentDojo and BIPIA. Neither ever enters training.
- [ ] Small adaptive red-team script. Report what still gets through.
- **Ship:** Agent Firewall with cross-benchmark results.

## Phase 5: MCP server, sandbox, launch (Days 9–10, Dec 29–31)
- [ ] MCP server: `verify_packet`, and `guard_tool_call` as an enforcing proxy that blocks messages it cannot read.
- [ ] Thin FastAPI wrapper in `apps/api`.
- [ ] Next.js sandbox: 3 preloaded scenarios served from saved results, Protection ON / OFF, fake tools only.
- [ ] Main demo: a payout is held because its amount came from a low-confidence field, and the approver sees the box on the scan.
- [ ] 3D telemetry explorer that shows only real exported data.
- [ ] READMEs and demo video.
- **Ship:** public repo and sandbox by Dec 31.

## If a phase runs late, cut in this order
1. 3D telemetry explorer (use a flat chart).
2. Size of the CORD slice (50 receipts instead of 100).
3. HTTP transport for the MCP server (keep `stdio`).
4. Adaptive red-team script (say in the README that it was not done).
5. Our own injection classifier (ship toolwall's published small model as an option and say so).

Never cut: ground truth accuracy, the held-out benchmark, Rule of Two tests, honest labels on results.

## Already cut to fit the sprint
- Comparing two CNN backbones.
- Comparing Tesseract with RapidOCR.
- The 20-packet Haiku / Sonnet / Opus comparison in D-001. The model choice stays unproven, and the README must say so.
