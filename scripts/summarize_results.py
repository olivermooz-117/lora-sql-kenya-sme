#!/usr/bin/env python3
"""Turn the individual result JSONs into a readable markdown summary.

Works with the new multi-split format produced by src/evaluate.py:
  results["splits"]["held_out" | "held_out_entity" | "held_out_novel"]
"""

from __future__ import annotations

import json
from pathlib import Path

RESULTS = Path("experiments/results")
OUT_MD = RESULTS / "summary.md"

SPLIT_ORDER = ["held_out", "held_out_entity", "held_out_novel"]
SPLIT_LABEL = {
    "held_out": "paraphrase",
    "held_out_entity": "entity",
    "held_out_novel": "novel",
}


def load_results():
    rows = []
    for f in sorted(RESULTS.glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        name = f.stem
        splits = data.get("splits")

        if splits:  # new multi-split format
            for split_name in SPLIT_ORDER:
                s = splits.get(split_name)
                if not s:
                    continue
                lo, hi = s.get("execution_accuracy_ci95", (None, None))
                rows.append({
                    "name": name,
                    "split": SPLIT_LABEL.get(split_name, split_name),
                    "n": s.get("n", 0),
                    "exact": s.get("exact_match_pct", 0),
                    "exec": s.get("execution_accuracy_pct", 0),
                    "ci": f"{lo}-{hi}" if lo is not None else "",
                    "parse_fail": s.get("parse_failures_pct", 0),
                    "few_shot": data.get("few_shot", 0),
                })
        else:  # legacy single-split format (fallback)
            rows.append({
                "name": name,
                "split": "legacy",
                "n": data.get("n", 0),
                "exact": data.get("exact_match_pct", 0),
                "exec": data.get("execution_accuracy_pct", 0),
                "ci": "",
                "parse_fail": data.get("parse_failures_pct", 0),
                "few_shot": 0,
            })
    return rows


def main():
    rows = load_results()

    lines = [
        "# Experiment Summary – LoRA Text-to-SQL (Kenyan SME)",
        "",
        "Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).",
        "Base model: Qwen2.5-0.5B-Instruct.",
        "",
        "Splits:",
        "- **paraphrase** (`held_out`) – new wording, entities seen in training",
        "- **entity** (`held_out_entity`) – unseen counties / products / ids",
        "- **novel** (`held_out_novel`) – query shapes never seen in training",
        "",
        "| Run | Split | N | Exact % | Exec % | 95% CI | Parse-fail % |",
        "|-----|-------|---|---------|--------|--------|--------------|",
    ]

    for r in rows:
        lines.append(
            f"| `{r['name']}` | {r['split']} | {r['n']} | "
            f"{r['exact']} | {r['exec']} | {r['ci']} | {r['parse_fail']} |"
        )

    lines.extend([
        "",
        "## Notes for the research write-up",
        "",
        "- Always report the **zero-shot** and **few-shot** baselines first.",
        "- Treat **entity** and **novel** as the real generalisation numbers.",
        "- The paraphrase set mostly measures robustness to wording.",
        "- Look for non-monotonic effects of rank (r=16 can overfit on tiny data).",
        "- High learning rates often increase parse failures.",
        "- Document runs that did worse than baseline or diverged – that is research.",
        "- With ~30–80 examples per split, a difference of a few points is within noise; prefer multi-seed results.",
        "",
    ])

    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD}")


if __name__ == "__main__":
    main()
