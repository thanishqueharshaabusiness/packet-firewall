# codeplan.md — Packet Verifier & Agent Firewall

## Project Mission
Build a two-part trust and control layer for document-driven AI agents:
1. **Packet Verifier (`packages/packet-verifier`)**: Splits messy PDF/image bundles with a PyTorch page sorter, extracts fields with Claude, links every field to a box on the page, runs deterministic rule checks, and calibrates field-level confidence so humans only review likely errors.
2. **Agent Firewall (`packages/agent-firewall`)**: Screens tool-output-shaped text for indirect prompt injections and enforces a deterministic "Rule of Two" permission gate outside the LLM before any external action runs.

## Which document wins
`docs/PACKET_VERIFIER.md`, `docs/AGENT_FIREWALL.md` and `docs/HOW_THEY_WORK_TOGETHER.md` win over every other file. Report conflicts; do not silently pick a side.

## Commands
- Install workspace: `uv sync --all-packages` (Python 3.12)
- Run all tests: `uv run pytest -q` (add `-m 'not ocr'` to skip the slower OCR test)
- Run security & policy tests only (from Phase 4): `pytest tests/test_firewall_policy.py -v`
- Lint & format: `uv run ruff check . && uv run ruff format --check .`
- Generate packets: `uv run python -m synthetic_packets.generate --split benchmark --count 50`
- Review set (20 damaged packets with boxes drawn): `uv run python -m synthetic_packets.review`
- OCR recall on clean vs damaged pages: `uv run python -m synthetic_packets.ocr_recall --packets 6`
- Run MCP server locally (from Phase 5): `python -m apps.mcp_server.server`
- Run demo API (from Phase 5): `uvicorn apps.api.main:app --reload --port 8000`

## Hard Architectural Guardrails (NEVER VIOLATE)
1. **Pure Core Packages**: `packages/*` are pure Python libraries. NEVER import `fastapi`, `starlette`, `mcp`, or frontend code there. NEVER import `evals/` from `packages/`: that is the answer key.
2. **Deterministic Authorization**: The Rule of Two check in `packages/agent-firewall/src/agent_firewall/policy.py` MUST be 100% deterministic Python. NEVER delegate final tool-call authorization to an LLM.
3. **The Agent Never Sets Risk**: Action risk comes only from the server-side `ToolRegistry`. Unknown tools are `EXTERNAL_ACTION`.
4. **Taint Only Goes Up**: Session taint is updated only through `merged_with()`. Never reset, rebuild or `model_copy` it.
5. **Log Every Decision**: Every `GuardDecision`, including allowed ones, is logged with a UTC timestamp and taint snapshot. If logging fails, the call does not run.
6. **Contract-First Schemas**: The `schemas.py` files and `evals/synthetic_packets/ground_truth.py` are the source of truth. Never change field names or types without updating downstream tests and getting explicit user approval first.
7. **Anthropic Extraction Standard**: Use the official `anthropic` Python SDK with structured outputs. The model comes from `ANTHROPIC_EXTRACTION_MODEL`; the default is recorded in `docs/decisions.md`. Never hardcode API keys. Check model IDs against Anthropic's docs, not memory.
8. **No Fake Benchmarks**: Never fabricate metrics or mock out security checks to make tests pass. Never train on benchmark packets.
9. **Synthetic Data Only**: Never commit or send real customer documents to an API. Fake IDs must be visibly marked SAMPLE and must not copy a real state's design.

## Workflow Protocol for Claude Code
- **Plan Before Coding**: Before any milestone in `docs/PLAN.md`, give a concise 5-bullet plan listing files to touch and wait for approval.
- **Test-First Bug & Security Fixes**: Write a failing `pytest` test first, then implement until green.
- **Verify Every Turn**: Run `pytest -q` and `ruff check .` before declaring any task finished.
- **Explain Choices**: The user is learning. Explain each design choice in plain English with one rejected alternative, and log it in `docs/decisions.md`.
- **End Every Session with a Log Entry**: Add to `docs/SESSION_LOG.md` what was built, files changed, and 3 things the user should be able to explain.
