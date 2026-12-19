#!/usr/bin/env python3
"""Per-phrasing error breakdown for one result file (works on old results too).

Examples that differ only by entity (county, product, id) almost always pass or
fail together, so the number of *phrasings* is closer to the real sample size
than the number of examples. This script:
  * re-scores strict and lenient (extra columns allowed) execution accuracy
    against the database, so runs made before the lenient metric still work;
  * groups results by phrasing template (joined from data/raw/*.json);
  * reports macro accuracy: the mean of per-phrasing accuracies.

Usage:
  python scripts/breakdown.py experiments/results/r8_lr2e-4_n250_bbench2_s1.json
  python scripts/breakdown.py RESULT.json --out experiments/results/breakdown_r8_s1.md
"""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.evaluate import execute_sql, get_db, lenient_match, results_match  # noqa: E402

DATA = Path("data/raw")


def load_templates(split):
    path = DATA / f"{split}.json"
    if not path.exists():
        return {}, {}
    items = json.loads(path.read_text(encoding="utf-8"))
    return (
        {x["question"]: x.get("template", x["question"]) for x in items},
        {x["question"]: x.get("ordered") for x in items},
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("result")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    data = json.loads(Path(args.result).read_text(encoding="utf-8"))
    conn = get_db()
    lines = [f"# Breakdown: `{Path(args.result).stem}`", ""]

    for split, res in data["splits"].items():
        tmpl_of, ordered_of = load_templates(split)
        groups = defaultdict(lambda: {"n": 0, "strict": 0, "lenient": 0, "family": ""})
        for d in res["details"]:
            gold_rows, _ = execute_sql(conn, d["gold_sql"])
            pred_rows, _ = execute_sql(conn, d["pred_sql"])
            ordered = ordered_of.get(d["question"])
            strict = pred_rows is not None and results_match(
                d["gold_sql"], gold_rows, pred_rows, ordered)
            lenient = strict or (pred_rows is not None and lenient_match(
                gold_rows, pred_rows, ordered, d["gold_sql"]))
            g = groups[tmpl_of.get(d["question"], d["question"])]
            g["n"] += 1
            g["strict"] += strict
            g["lenient"] += lenient
            g["family"] = d.get("family") or ""

        n = sum(g["n"] for g in groups.values())
        strict = sum(g["strict"] for g in groups.values())
        lenient = sum(g["lenient"] for g in groups.values())
        macro = sum(g["strict"] / g["n"] for g in groups.values()) / len(groups)
        lines += [
            f"## {split}",
            "",
            f"- examples: {n}, distinct phrasings: {len(groups)}",
            f"- strict exec: {strict}/{n} ({100 * strict / n:.1f}%), "
            f"lenient exec: {lenient}/{n} ({100 * lenient / n:.1f}%)",
            f"- macro accuracy over phrasings (strict): {100 * macro:.1f}%",
            "",
            "| Family | Phrasing | n | strict | lenient |",
            "|--------|----------|---|--------|---------|",
        ]
        for tmpl, g in sorted(groups.items(), key=lambda kv: (kv[1]["strict"] / kv[1]["n"], kv[0])):
            if g["strict"] == g["n"] and len(groups) > 25:
                continue  # hide fully-passing phrasings in big splits
            lines.append(
                f"| {g['family']} | {tmpl[:70]} | {g['n']} | "
                f"{g['strict']}/{g['n']} | {g['lenient']}/{g['n']} |")
        lines.append("")

    text = "\n".join(lines)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"\nWritten to {args.out}")


if __name__ == "__main__":
    main()
