# System Architecture: Packet Verifier & Agent Firewall

Where files disagree, `PACKET_VERIFIER.md`, `AGENT_FIREWALL.md` and `HOW_THEY_WORK_TOGETHER.md` win.
Reasons for the choices below are in `decisions.md`.

## 1. Data flow

```text
[Messy PDF / scan / fax / phone photos]
             │
             ▼
┌─ PACKET VERIFIER ──────────────────────────────────────────┐
│ 1. Pre-flight    render pages (pypdfium2), rotation, blur  │
│ 2. Page sorter   PyTorch CNN: page type + document starts  │
│ 3. Grounding     OCR words, each with an ID and a box      │
│ 4. Extraction    Claude fills a schema, cites OCR word IDs │
│ 5. Rule checks   totals, dates, signatures, cross-document │
│ 6. Calibrator    P(field is correct) from cheap signals    │
│ 7. Review queue  flagged fields + reason + box             │
└────────────────────────────────────────────────────────────┘
             │ VerifiedPacket (all content marked untrusted)
             ▼
┌─ AGENT FIREWALL ───────────────────────────────────────────┐
│ Sticky session taint:  untrusted input?  sensitive data?   │
│ Injection classifier:  triage signal only                  │
│ Per-call risk:         looked up in ToolRegistry           │
│ Rule of Two gate:      both taints + external = hold/block │
│ Audit log:             every decision, allowed or not      │
└────────────────────────────────────────────────────────────┘
             │
             ▼
   Tools (reachable only through the gate)

[synthetic packet generator] ──> pages ──> Packet Verifier ──> VerifiedPacket ─┐
             └──────────────> GroundTruthPacket (answer key) ──────> evals compare
```

## 2. Packet Verifier

- **Pre-flight.** `pypdfium2` renders pages. We measure rotation, skew and blur (Laplacian variance).
- **Page sorter (PyTorch).** Fine-tuned ResNet-18 or EfficientNet-B0. It predicts a page type and whether the page starts a new document. The second output is needed because two tow slips in a row have no type change to split on.
- **Grounding.** Local OCR gives every word an ID and a box. Claude returns the word IDs it used, and code turns them into a box. We never ask Claude for coordinates: Anthropic's docs call its localization approximate.
- **Extraction.** Claude structured outputs with one small schema per document type. This request schema is separate from `VerifiedPacket`: Claude must never fill in its own `calibrated_confidence`. Damage photos are not sent for extraction.
- **Rule checks.** Deterministic, per document and across documents.
- **Calibrator.** Logistic regression (scikit-learn) and a small MLP (PyTorch) train on the same features and the same split. We report both and ship the better one. A tie goes to logistic regression.
- **Boxes** are on the page as received, before deskew, so reviewers see them on the real scan.

## 3. Agent Firewall

| Rule of Two input | Where it lives | Can it go back down? |
|---|---|---|
| `has_untrusted_input` | `SessionTaintState` | No |
| `has_sensitive_data` | `SessionTaintState` | No |
| Action risk | `ToolRegistry`, looked up for each call | Not session state at all |

There is no `requested_external_action` flag. Risk belongs to one call, so a held email does not block a later read-only lookup in the same session.

- **ToolRegistry** is built by the host at startup. The agent never sees or edits it. Unknown tools count as external actions.
- **Any tool with network egress is external**, including "read-only" web fetches, because a URL can carry data out.
- **Reading is tainting.** Each `ToolSpec` says whether its output is untrusted or sensitive. The taint is applied before the output reaches the agent.
- **Gate outcomes:**

| Situation | Outcome |
|---|---|
| Both taints + external action | Hold for a human. Block if no approval channel exists |
| Classifier flags the text + external action | Hold for a human |
| Everything else | Allow |

- **Classifier** (DistilBERT, DeBERTa-v3-small or ModernBERT) can only make an outcome stricter. It can never permit something the rule holds.
- **Approvals** are bound to one call and its exact arguments, work once, and expire.
- **Audit log** stores a UTC timestamp, taint snapshot, registry version and a keyed hash of the arguments.

### Trust boundary

The guard only works if the agent has no other route to the tools. `guard()` and the MCP server must therefore act as a proxy that executes the tool itself. A `guard_tool_call` tool the agent may choose to call is advice, not enforcement. Session IDs are issued by the host, never by the agent.

## 4. Package boundaries

- `packages/*` are pure libraries: no web, MCP or frontend imports. Neither package imports the other.
- `evals/` may import `packages/`. `packages/` must never import `evals/`, or the pipeline could see the answer key.
- PyTorch is an optional extra, so installing the firewall's policy engine does not pull it in.

## 5. Non-goals

- We do not train OCR or a vision-language model from scratch.
- We do not claim to solve prompt injection. We claim measured detection gains plus damage control.
- v1 has no voice intake, LayoutLMv3 or second domain.
- The web demo launches with preloaded scenarios only: no uploads, rate limited.
