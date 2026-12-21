# Reuse plan: what to take from existing projects

Reviewed 2026-12-21 by reading source code. Nothing was run. Claims about how well a project works are its own unless marked otherwise.

## 1. What we may copy

| Project | Licence | Copy code? | Reviewed at |
|---|---|---|---|
| [taintgate](https://github.com/rudratoshs/taintgate) | MIT | Yes, with notice | `dbfc9080d1` |
| [buried-injections](https://github.com/rudratoshs/buried-injections) | MIT | Yes, with notice | `073d1de361` |
| [toolwall](https://github.com/bryteai/toolwall) | Apache-2.0 | Yes, with notice and changes stated | `d2f2cfd350` |
| [tool-call-guard](https://github.com/binaydhakal/tool-call-guard) | MIT | Yes, with notice | `60668fea53` |
| [wall-a](https://github.com/superwavvy/wall-a) | MIT | Yes, but it is TypeScript, so port the design | `ca7cb679c7` |
| [typesafe-public-examples](https://github.com/typesafe-ai/typesafe-public-examples) | MIT code; some folders hold data under other licences | Yes, but the example needs their paid model | `d9ce462167` |
| [forensic_analysis_platform](https://github.com/juanceresa/forensic_analysis_platform) | **AGPL-3.0** | **No.** Ideas only | `decb41b544` |
| [AI-Document-Verification-System](https://github.com/dksrinath/AI-Document-Verification-System) | **None** | **No.** No licence means no permission. Ideas only | `732cea4e7a` |

**Rules for copied code**
1. Copy small files into our repo; do not add these packages as dependencies. Most have 0 to 34 stars and one author.
2. Each copied file starts with its source URL, commit, licence and what we changed.
3. `THIRD_PARTY_NOTICES.md` lists every copied file, with the full licence texts in `LICENSES/`.
4. Every copied file gets our own tests, including one for each weakness listed below.

## 2. Corrections to the comparison you were given

| Claim | What I found |
|---|---|
| Others do not track session taint | **Wrong.** wall-a and taintgate both do |
| Nobody enforces all three Rule of Two conditions | **Wrong.** [Open Edison](https://github.com/Edison-Watch/open-edison) (290 stars, GPL-3.0) says it tracks private data, untrusted content and external communication per session, and blocks when all three are set. I read its README, not its code |
| Nobody calibrates confidence | True of the three repos listed. But [extracture](https://pypi.org/project/extracture/) (MIT) advertises temperature-scaled confidence plus grounding. I read its package page, not its code |
| Prompt Guard 2 "collapses" on buried attacks | Only at its default threshold: 1%. Tuned, it caught 97–100% per domain. The author warns that all these attacks share one template |
| toolwall's judge is v0.2 | v0.3 is current, and much better on long text |

**So do not claim** "first" or "only" for taint tracking, the Rule of Two or calibration.

**What still looks different** (I found no project doing these, which is not proof that none exists):
1. A published silent-error rate and auto-approval curve on degraded multi-document packets, with exact ground truth.
2. Injection tests where the attack is printed on a page and arrives through real OCR noise.
3. **The link between the two halves:** a payout is held because its amount came from a low-confidence field, and the approver sees the exact box on the scan. This is the strongest idea here, and it needs both of your libraries.

## 3. Firewall projects

### taintgate: the closest match, and not on your list
**Take**
- `args_digest()` and its tests: an approval is tied to the exact arguments.
- `_squash()` and the `untrusted` / `from_user` checks: did the user type this value, or did it come from a document?
- `_is_private_host()`: catches disguised internal addresses such as `2852039166`.
- "Strictest rule wins", so rule order can never open a hole.
- Its two expected-failure tests for base64 and reversed values, kept as honest known limits.

**Fix**
- The digest is a plain SHA-256. A licence number can be guessed from that, so ours is keyed (HMAC).
- `default=str` can give two different objects the same digest. We reject arguments that are not plain JSON.
- Short values (under 4 characters after cleanup) are treated as unknown origin. For money we need the field link instead.
- It has no sensitive-data flag and no audit log (the log is on its roadmap).

### buried-injections: saves the most evaluation work
**Take**
- `agentdojo_texts()`: 629 attacks and 97 benign cases from AgentDojo, **with no agent run and no API cost**.
- `at_budget.py`: choose the threshold on some domains, test on an unseen one, report the **worst** domain with confidence intervals.
- `templates.py`: the same attack reworded, encoded, translated or phrased politely.
- `register_pairs.py`: 40 command/polite pairs (originally MIT, from hedgerow-dev).

**Fix**
- 97 benign cases is too few to measure a 1% false-alarm rate. We add our own benign OCR pages.
- Report results by attack template, or we may only be detecting AgentDojo's wrapper.

### toolwall: best training recipe
**Take**
- **Paired dilution:** the same document with and without an attack at a random position, so length and format give nothing away. Its v0.2 learned "long means safe" without this.
- Overlapping windows scored by the highest window, which also shows where the attack is.
- `unicode_tags.py` and `markdown_exfil.py`: small deterministic checks for hidden characters and data-leaking image links.
- Generated texts in `training/_gen_v0_3/`: 1,986 attacks, 1,896 harmless instructions and 389 discussions of attacks. Released as Apache-2.0, generated with DeepSeek.
- MCP proxy layout: relay messages, and remember each tool's description so a later change is caught.
- `fake_mcp_server.py` as a test fixture.
- Its published v0.3 weights, **as a baseline to compare against**.

**Avoid**
- Its assembled training data: it includes BIPIA, which we keep for testing only.
- **It fails open:** unreadable messages pass through unchanged, and a failed classifier counts as "no signal". Ours must block or hold.
- The proxy filters what tools return. It does not decide whether a call may run.
- The persuasive-wording rule: it caused most of its false alarms on long documents.

**Lessons**
- Every guard it tested failed on naive attacks in long documents. Score one page at a time.
- Its larger model took 8.7 s for 8,000 characters on a laptop CPU. Use a small model, and serve saved results in the demo.

### tool-call-guard: small, clean policy engine
**Take**
- An injected clock, so expiry tests need no waiting.
- Dry-run mode: log what would be blocked without blocking.
- Check arguments before using up a rate limit.

**Avoid**
- `wrap()` checks only the first argument, then passes the rest to the tool **unchecked**. We bind and check every argument.
- It logs raw arguments by default, and its default can be set to "allow".

### wall-a: best approval flow
**Take (rewritten in Python)**
- One-time approval using a single atomic state change, so two requests cannot both use it.
- Five-minute expiry, with the hash checked again just before running.
- Audit entries chained by hash, so edits show up.
- Its six attack scenarios, as a template for our demo and tests.

**Avoid**
- **The caller supplies the session ID** (`x-session-id`). A new ID gives an agent a clean session. Ours come from the host.
- Only `fetch_url` sets taint. Reading a file does not.
- Taint can be cleared by a person. Our rule is that it never clears.
- Risk is a point score with hard-coded domains such as `evil.com`.

## 4. Document projects

### typesafe OCR cookbook
**Take the idea:** check each value twice, once against the whole page and once against a zoomed crop of its box. In their example each check caught an error the other missed. That was two invoices, so it is a hint, not proof.
- We do it with Haiku and use it as **a new signal for the calibrator**, not as a fixed cut-off.
- Reuse the small `annotate()` box-drawing function for the review images.

**Avoid:** the TypeSafe SDK. It needs their hosted model, and they say its image feature is not ready for production.

### forensic_analysis_platform (AGPL: ideas only)
- Verification levels: "AI read this" vs "a person confirmed this" should be visible on every value.
- Processing writes files and the website only reads them. That suits our sandbox, which should never call Claude.
- Do not copy its code, prompts, configuration or interface.

### AI-Document-Verification-System (no licence: ideas only)
- Useful: the list of cross-document checks (names, dates, addresses, ID formats).
- **Important warning:** its rules return PASS when there is not enough data to check. **Our schema has the same flaw:** `RuleCheckResult.passed` is true or false, with no way to say "could not check".
- It removes separators from dates and compares the text, so `2024-01-02` and `02/01/2024` do not match. We convert to one format first.
- Its sample data contains ID images. Do not copy them.

## 5. Schema changes this suggests

| When | Change | Why |
|---|---|---|
| **Now** | `RuleCheckResult.passed: bool` becomes `status: passed / failed / not_checked` | A skipped check must not look like a pass |
| **Now** | Add `crop_check_agreement` (0 to 1, or empty) to `ExtractedField` | New calibrator signal; empty means not measured |
| Phase 3 | Add a `FieldReview` record: who confirmed or corrected a value, and when | Separates "AI read" from "human confirmed" |
| Phase 4 | Add argument origins to `GuardDecision`: typed by the user, copied from a document, or unknown, plus the matching field | Enables the link between the two halves |

## 6. Updated sprint

### Days 1–2 (Dec 21–22): workspace, generator, OCR
- As already planned, plus the two schema changes above.
- Add `THIRD_PARTY_NOTICES.md` and `LICENSES/`.
- The generator can print hidden instructions on pages, using polite and command wording. Attack wording for training and testing is kept separate from the start.

### Days 3–4 (Dec 23–24): page sorter, extraction, rules
- Rules return `not_checked` when data is missing. Dates, names and IDs are normalised before comparing.
- Add the crop check with Haiku, on the 5-packet trial first, to see its cost.
- Batch job for calibrator data submitted by the end of Dec 24.

### Days 5–6 (Dec 25–26): calibrator and benchmark
- Train with and without the crop check, and report whether it helped.
- Publish the silent-error rate and auto-approval curve. Run CORD once.

### Days 7–8 (Dec 27–28): firewall
- **Day 7, no ML:** policy engine, host-issued sessions, provenance check, HMAC digest, one-time approvals, hash-chained audit log. Tests come first and cover every "Avoid" above.
- **Day 8, ML:** build paired-dilution data from our own OCR pages, train DeBERTa-v3-small once on Colab, then run the copied benchmark.
- Compare against regex, toolwall v0.3 and Prompt Guard 2, each **with its threshold tuned the same way**. toolwall trained on BIPIA's training split, so mark its BIPIA score.
- If Day 8 slips, ship toolwall's published small model as the optional classifier and say so.

### Days 9–10 (Dec 29–31): MCP proxy, sandbox, launch
- The proxy decides on the call **before** it runs and scans the result **after**. Unreadable messages are blocked.
- Demo: a payout is held because its amount came from a blurry field, with the box shown to the approver.
- The sandbox reads saved results only.

## 7. What this saves, and what it does not

**Saves work:** the AgentDojo loader and scoring, the training recipe and 4,271 generated texts, hidden-character and link checks, approval and provenance logic, and test scenarios.

**Still ours to build:** the generator, page sorter, grounding, rules, calibrator, the Rule of Two engine, the link between the two halves, and the demo.

Most of the reuse lands on Days 7–10. Days 1–6 barely get shorter, so **December 24 is still the critical date**.
