# Packet Verifier

**AI that reads messy document bundles, and tells you which parts it might have gotten wrong.**

---

## 1. The problem in one paragraph

Insurance, healthcare, legal, logistics, compliance and government teams all receive information as messy bundles: faxes, scans, crooked phone photos, and several documents stapled into one PDF. AI can now read these documents well, but it still cannot reliably tell when it has read something wrong. It skips a ticked checkbox, drops a table row, or misreads a sideways scan, and it reports the result with the same confidence as a correct answer. Because nobody can tell which fields are wrong, companies keep paying people to re-check every field, which cancels out most of the savings from automation.

Packet Verifier is the layer that fixes that. It does not try to out-read the big models. It adds what they are missing: **calibrated confidence, page-level proof for every value, rule checks, and a review queue that only shows humans the fields that are likely wrong.**

## 2. Evidence that this is still unsolved (2025-2026)

| Failure | Evidence |
|---|---|
| Checkboxes | Humans score 97.5 on CheckboxQA; the best model scores 83.2 and GPT-4o 66.7 ([CheckboxQA](https://arxiv.org/html/2504.10419v1)) |
| Rotated pages | Rotating DocVQA images dropped InternVL3-14B from 90.9% to 35.2% ([OCRBench v2](https://arxiv.org/html/2501.00321v2)) |
| Old scans | Every system tested scores below about 50 on old scans ([olmOCR 2](https://arxiv.org/html/2510.19817v1)) |
| Mixed bundles | Splitting a packet into its documents is still a bottleneck, and one wrong boundary breaks every page after it ([DocSplit](https://arxiv.org/html/2602.15958v1)) |
| Silent errors | Parsers can return a valid-looking table while silently dropping rows or values ([Reducto CEO interview](https://jxnl.co/writing/2025/09/11/why-most-document-parsing-sucks-adit-reducto/)) |
| Bad self-confidence | LLM logprob confidence marked nearly every invoice field correct (AUC 0.705). A small model on cheap signals reached AUC 0.928 and 99.1% accuracy on the 80% of fields it auto-approved ([Beyond Logprobs](https://arxiv.org/pdf/2606.24420)) |
| Weak grounding | Single-pass vision models score about 6 on visual grounding where classic OCR with boxes scores over 70 ([ParseBench](https://arxiv.org/html/2604.08538v3), vendor-published) |

Companies building versions of this pipeline include Reducto (parsing), Tennr (healthcare referrals), EvenUp (legal medical records), HappyRobot (freight paperwork) and Valkai (life-sciences regulatory work).

## 3. Who it helps

- **Operations teams** who manually re-check every extracted field. They review only the flagged ones.
- **Engineering teams** who cannot prove their document AI is reliable. They get a measured silent-error rate.
- **Compliance and audit teams** who need every number traceable to its source. Every field links to a box on the page.

## 4. First test case: auto insurance claim after a tow

One packet contains:

| Document | Hard parts it tests |
|---|---|
| Tow slip | Handwriting-style fields, dates, plate and VIN |
| Damage photos | Phone photos, rotation, blur |
| Repair invoice | Line-item tables, totals that must add up |
| Insurance claim form | Checkboxes, signatures, policy numbers |
| Driver ID | Small dense text, sensitive personal data |

All data is synthetic, so every field, page boundary and box has known ground truth. The design is domain-swappable: a new vertical means a new schema and a new rule pack, not a new system.

## 5. How it works

```text
Messy bundle (PDF / images)
   │
   ▼
1. Pre-flight      render pages, detect rotation, score blur
   │
   ▼
2. Page sorter     PyTorch image classifier labels each page's document type
   │               and splits the bundle where the type changes   ← neural network #1
   ▼
3. Grounding       OCR returns every word with its bounding box
   │
   ▼
4. Extraction      Claude fills a per-document schema and returns
   │               the OCR word IDs it used for each field
   ▼
5. Rule checks     deterministic code: totals add up, dates in order,
   │               required signatures present, formats valid
   ▼
6. Calibrator      small model predicts "this field is probably wrong"
   │               from cheap signals                              ← neural network #2
   ▼
7. Review queue    flagged fields go to a human, with the reason and the
                   highlighted box on the page
```

### The two trained models

**Page sorter (PyTorch).** A pretrained image model (ResNet-18 or EfficientNet-B0) fine-tuned on synthetic pages. It labels each page and finds document boundaries. Trains on a free Colab or Kaggle GPU in roughly 1 to 2 hours (estimate).

**Confidence calibrator.** Predicts whether an extracted field is wrong, using signals like:
- Do two extraction passes agree?
- OCR confidence on the field's region
- Page blur and rotation
- Did the value pass its rule checks?
- Was the value found on the page at all (grounding)?
- Field type (checkbox, money, date, free text)

We train **both** a logistic regression and a small PyTorch MLP on the same signals and ship whichever performs better. If the simple model ties, we ship the simple one and say so.

## 6. What we measure (the README report card)

| Metric | Why it matters |
|---|---|
| Page classification accuracy, clean vs degraded | The page sorter works and how robust it is |
| Packet split accuracy | Comparable to the DocSplit framing |
| Field exact match by field type | Shows exactly where extraction breaks |
| **Silent error rate** (wrong fields that were not flagged) | The number businesses actually care about |
| Calibrator AUROC and calibration error vs raw LLM confidence | Proves our model beats the LLM's self-report |
| Accuracy at a fixed auto-approval rate (for example 80%) | "Straight-through processing" in business terms |
| Grounding accuracy (does the box contain the value) | Proves the provenance works |
| Cost and latency per packet | Deployment thinking |

The benchmark set is 30 to 50 deliberately hard packets, kept separate from training data. No metric is ever estimated or faked.

## 7. How developers use it

```python
from packet_verifier import verify

result = verify("claim_bundle.pdf", schema="tow_claim")
for field in result.flagged_fields():
    print(field.field_name, field.review_reason, field.bbox)
```

It is also available as an MCP tool (`verify_packet`) for Claude Code, Cursor and any MCP-compatible agent.

## 8. Non-goals

- We do not train OCR or a vision-language model from scratch.
- We do not claim perfect extraction. We claim honest, measured confidence.
- v1 does not include voice intake, LayoutLMv3 fine-tuning or a second domain. Those are later releases.

## 9. Questions an interviewer will ask

1. Why train your own page sorter instead of asking Claude to split the bundle?
2. Why not just trust the LLM's confidence score?
3. How did you get ground truth for the calibrator?
4. What happens when OCR misses a word that Claude extracted correctly?
5. Logistic regression or neural net: which won, and why?
6. What would change to support medical referrals instead of tow claims?
7. What does it cost per packet, and how would you cut that in half?
