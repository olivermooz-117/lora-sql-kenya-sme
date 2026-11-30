#!/usr/bin/env python3
"""Turn the individual result JSONs into a readable markdown summary."""

import json
from pathlib import Path

RESULTS = Path("experiments/results")
out_md = RESULTS / "summary.md"

rows = []
for f in sorted(RESULTS.glob("*.json")):
    data = json.loads(f.read_text())
    name = f.stem
    rows.append({
        "name": name,
        "exact": data.get("exact_match_pct", 0),
        "exec": data.get("execution_accuracy_pct", 0),
        "parse_fail": data.get("parse_failures_pct", 0),
        "n": data.get("n", 0),
    })

lines = [
    "# Experiment Summary – LoRA Text-to-SQL (Kenyan SME)",
    "",
    "Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).",
    "Base model: Qwen2.5-0.5B-Instruct.",
    "",
    "| Run | Exact Match % | Execution Acc % | Parse Fail % |",
    "|-----|---------------|-----------------|--------------|",
]

for r in rows:
    lines.append(
        f"| `{r['name']}` | {r['exact']} | {r['exec']} | {r['parse_fail']} |"
    )

lines.extend([
    "",
    "## Notes for the research write-up",
    "",
    "- Always report the **baseline** (zero-shot base model) first.",
    "- Look for non-monotonic effects of rank (sometimes r=16 overfits on tiny data).",
    "- Learning rate that is too high often increases parse failures.",
    "- Very small data (100 examples) usually gives large gains over baseline but plateaus quickly.",
    "- Document runs that diverged, OOM, or produced worse-than-baseline results – that is research.",
    "",
])

out_md.write_text("\n".join(lines))
print(f"Wrote {out_md}")