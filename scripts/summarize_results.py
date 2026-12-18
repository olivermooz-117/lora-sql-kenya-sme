#!/usr/bin/env python3
"""Turn result JSONs into a markdown summary (per split, with 95% CIs).

Runs named <config>_s<seed>.json are also aggregated across seeds (mean ± sd).
"""

import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path("experiments/results")
SPLITS = ["held_out", "held_out_entity", "held_out_novel"]
LABELS = {"held_out": "Paraphrase", "held_out_entity": "Unseen entities",
          "held_out_novel": "Novel shapes"}

runs = {}
for f in sorted(RESULTS.glob("*.json")):
    data = json.loads(f.read_text())
    if "splits" in data:
        runs[f.stem] = data["splits"]


def cell(split):
    if split is None:
        return "–"
    lo, hi = split["execution_accuracy_ci95"]
    return f"{split['execution_accuracy_pct']} ({lo}–{hi})"


header = "| Run | " + " | ".join(f"{LABELS[s]} exec % (95% CI)" for s in SPLITS) + " | Parse fail % (paraphrase) |"
sep = "|" + "---|" * (len(SPLITS) + 2)
lines = [
    "# Experiment Summary – LoRA Text-to-SQL (Kenyan SME)", "",
    "Base model: Qwen2.5-0.5B-Instruct. CPU only. Execution accuracy with 95% Wilson intervals.", "",
    "## All runs", "", header, sep,
]
for name, splits in runs.items():
    pf = splits.get("held_out", {}).get("parse_failures_pct", "–")
    lines.append(f"| `{name}` | " + " | ".join(cell(splits.get(s)) for s in SPLITS) + f" | {pf} |")

groups = defaultdict(list)
for name, splits in runs.items():
    m = re.match(r"(.+)_s\d+$", name)
    if m:
        groups[m.group(1)].append(splits)

multi = {k: v for k, v in groups.items() if len(v) > 1}
if multi:
    lines += ["", "## Across seeds (mean ± sd of execution accuracy %)", "",
              "| Config | Seeds | " + " | ".join(LABELS[s] for s in SPLITS) + " |",
              "|" + "---|" * (len(SPLITS) + 2)]
    for cfg, group in sorted(multi.items()):
        cols = []
        for s in SPLITS:
            vals = [g[s]["execution_accuracy_pct"] for g in group if s in g]
            cols.append(f"{statistics.mean(vals):.1f} ± {statistics.stdev(vals):.1f}" if len(vals) > 1 else "–")
        lines.append(f"| `{cfg}` | {len(group)} | " + " | ".join(cols) + " |")

lines += ["", "Report the baseline and few-shot rows first, and include runs that did worse than baseline.", ""]
(RESULTS / "summary.md").write_text("\n".join(lines))
print(f"Wrote {RESULTS / 'summary.md'}")
