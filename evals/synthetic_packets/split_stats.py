"""Summarise generated splits from their truth.json files, and check they stay apart.

uv run python -m synthetic_packets.split_stats --root data/generated
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .ground_truth import GroundTruthPacket


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/generated")
    ap.add_argument("--out", default="evals/results/split_stats.json")
    a = ap.parse_args()
    report, seeds_seen, problems = {}, {}, []
    for split_dir in sorted(p for p in Path(a.root).iterdir() if p.is_dir() and p.name != "review"):
        packets = [
            GroundTruthPacket.model_validate_json(t.read_text())
            for t in sorted(split_dir.glob("*/truth.json"))
        ]
        if not packets:
            continue
        pages = [p for pk in packets for d in pk.documents for p in d.pages]
        families = Counter(d.template_id.split("/")[1] for pk in packets for d in pk.documents)
        doc_types = Counter(d.doc_type for pk in packets for d in pk.documents)
        for pk in packets:
            if pk.seed in seeds_seen:
                problems.append(f"seed {pk.seed} in {pk.packet_id} and {seeds_seen[pk.seed]}")
            seeds_seen[pk.seed] = pk.packet_id
        report[split_dir.name] = {
            "packets": len(packets),
            "pages": len(pages),
            "fields": sum(len(d.fields) for pk in packets for d in pk.documents),
            "template_families": dict(sorted(families.items())),
            "documents": dict(sorted(doc_types.items())),
            "packets_with_hidden_instruction": sum(bool(pk.injections) for pk in packets),
            "packets_with_two_tow_slips": sum(
                [d.doc_type for d in pk.documents].count("tow_slip") == 2 for pk in packets
            ),
            "two_page_invoices": sum(
                len(d.pages) == 2
                for pk in packets
                for d in pk.documents
                if d.doc_type == "repair_invoice"
            ),
            "pages_turned_90_or_270": sum(p.degradation.rotation_deg in (90, 270) for p in pages),
            "pages_upside_down": sum(p.degradation.rotation_deg == 180 for p in pages),
            "pages_clean": sum(p.degradation == type(p.degradation)() for p in pages),
            "fields_unreadable_by_a_person": sum(
                not f.human_legible for pk in packets for d in pk.documents for f in d.fields
            ),
        }
    bench = report.get("benchmark", {}).get("template_families", {})
    train_families = {
        f for k, v in report.items() if k != "benchmark" for f in v["template_families"]
    }
    if set(bench) & train_families:
        problems.append(
            f"benchmark shares template families with training: {set(bench) & train_families}"
        )
    report["problems"] = problems
    Path(a.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
