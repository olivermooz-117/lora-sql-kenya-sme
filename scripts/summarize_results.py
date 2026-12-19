#!/usr/bin/env python3
"""Summarize per-run results and aggregate repeated seeds (mean +/- sample SD)."""
from __future__ import annotations

import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

RESULTS = Path("experiments/results")
OUT_MD = RESULTS / "summary.md"

SPLIT_ORDER = ["held_out", "held_out_entity", "held_out_novel"]
SPLIT_LABEL = {
    "held_out": "paraphrase",
    "held_out_entity": "entity",
    "held_out_novel": "compositional",
}
RUN_RE = re.compile(
    r"^r(?P<rank>\d+)_lr(?P<lr>.+?)_n(?P<size>\d+)"
    r"(?:_b(?P<benchmark>[A-Za-z0-9.-]+))?_s(?P<seed>\d+)$"
)


def percentage(count, n):
    return round(100.0 * count / n, 4) if n else 0.0


def load_results():
    rows = []
    for path in sorted(RESULTS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        name = path.stem
        match = RUN_RE.match(name)
        run = match.groupdict() if match else {}
        splits = data.get("splits")

        if splits:
            for split_name in SPLIT_ORDER:
                result = splits.get(split_name)
                if not result:
                    continue
                n = result.get("n", 0)
                lo, hi = result.get("execution_accuracy_ci95", (None, None))
                rows.append({
                    "name": name,
                    "split": SPLIT_LABEL.get(split_name, split_name),
                    "n": n,
                    "exact": percentage(result.get("exact_match", 0), n),
                    "exec": percentage(result.get("execution_accuracy", 0), n),
                    "lenient": (
                        percentage(result["execution_accuracy_lenient"], n)
                        if "execution_accuracy_lenient" in result else None
                    ),
                    "ci": f"{lo}-{hi}" if lo is not None else "",
                    "parse_fail": percentage(result.get("parse_failures", 0), n),
                    "seed": run.get("seed"),
                    "group": (
                        f"r{run['rank']}_lr{run['lr']}_n{run['size']}"
                        f"_b{run.get('benchmark') or 'legacy'}"
                        if match else None
                    ),
                })
        else:
            n = data.get("n", 0)
            rows.append({
                "name": name,
                "split": "legacy",
                "n": n,
                "exact": data.get("exact_match_pct", 0),
                "exec": data.get("execution_accuracy_pct", 0),
                "lenient": None,
                "ci": "",
                "parse_fail": data.get("parse_failures_pct", 0),
                "seed": None,
                "group": None,
            })
    return rows


def aggregate_runs(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["group"] and row["seed"] is not None:
            groups[(row["group"], row["split"])].append(row)

    aggregates = []
    for (name, split), items in sorted(groups.items()):
        if len(items) < 2:
            continue
        values = {}
        for metric in ("exec", "exact", "parse_fail"):
            samples = [item[metric] for item in items]
            values[metric] = (
                f"{statistics.mean(samples):.1f} +/- {statistics.stdev(samples):.1f}"
            )
        aggregates.append({
            "name": name,
            "split": split,
            "seeds": ", ".join(sorted(item["seed"] for item in items)),
            **values,
        })
    return aggregates


def main():
    rows = load_results()
    aggregates = aggregate_runs(rows)

    lines = [
        "# Experiment Summary - LoRA Text-to-SQL (Kenyan SME)",
        "",
        "Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).",
        "Base model: Qwen2.5-0.5B-Instruct.",
        "",
        "Benchmark note: rows with `_bbench2_` use benchmark v2; older rows are retained for historical comparison.",
        "",
        "Exec % is strict (headline). Lenient % also accepts extra columns in the prediction; `-` = run predates the metric (use scripts/breakdown.py).",
        "",
        "| Run | Split | N | Exact % | Exec % | Lenient % | 95% CI | Parse-fail % |",
        "|-----|-------|---|---------|--------|-----------|--------|--------------|",
    ]

    for row in rows:
        lines.append(
            f"| `{row['name']}` | {row['split']} | {row['n']} | "
            f"{row['exact']:.1f} | {row['exec']:.1f} | "
            f"{'-' if row['lenient'] is None else format(row['lenient'], '.1f')} | {row['ci']} | "
            f"{row['parse_fail']:.1f} |"
        )

    lines.extend(["", "## Multi-seed aggregates (mean +/- sample SD)", ""])
    if aggregates:
        lines.extend([
            "| Configuration | Split | Seeds | Execution % | Exact % | Parse-fail % |",
            "|---------------|-------|-------|-------------|---------|--------------|",
        ])
        for row in aggregates:
            lines.append(
                f"| `{row['name']}` | {row['split']} | {row['seeds']} | "
                f"{row['exec']} | {row['exact']} | {row['parse_fail']} |"
            )
    else:
        lines.append("No configuration has results from at least two seeds yet.")

    lines.extend([
        "",
        "## Interpretation notes",
        "",
        "- Report zero-shot and few-shot baselines before fine-tuned results.",
        "- The entity split tests unseen values with familiar query templates; it is not a structural SQL holdout.",
        "- The compositional split tests combinations such as HAVING, correlated subqueries, CASE, scalar aggregates and date grouping.",
        "- The paraphrase split measures wording robustness; inspect gold-question ambiguity before attributing failures to the model.",
        "- Compare multi-seed means and standard deviations before claiming a configuration is better.",
        "- Preserve failed and regressed runs as part of the experiment record.",
        "",
    ])

    RESULTS.mkdir(parents=True, exist_ok=True)
    OUT_MD.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUT_MD}")
    print(f"Individual rows: {len(rows)}; multi-seed aggregates: {len(aggregates)}")


if __name__ == "__main__":
    main()
