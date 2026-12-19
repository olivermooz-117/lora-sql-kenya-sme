# Experiment Summary - LoRA Text-to-SQL (Kenyan SME)

Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).
Base model: Qwen2.5-0.5B-Instruct.

Benchmark note: rows with `_bbench2_` use benchmark v2; older rows are retained for historical comparison.

Exec % is strict (headline). Lenient % also accepts extra columns in the prediction; `-` = run predates the metric (use scripts/breakdown.py).

| Run | Split | N | Exact % | Exec % | Lenient % | 95% CI | Parse-fail % |
|-----|-------|---|---------|--------|-----------|--------|--------------|
| `baseline_bench2` | paraphrase | 82 | 11.0 | 32.9 | - | 23.7-43.7 | 18.3 |
| `baseline_bench2` | entity | 92 | 19.6 | 27.2 | - | 19.1-37.0 | 18.5 |
| `baseline_bench2` | compositional | 30 | 3.3 | 20.0 | - | 9.5-37.3 | 43.3 |
| `fewshot5_bench2` | paraphrase | 82 | 34.1 | 45.1 | - | 34.8-55.9 | 4.9 |
| `fewshot5_bench2` | entity | 92 | 37.0 | 58.7 | - | 48.5-68.2 | 1.1 |
| `fewshot5_bench2` | compositional | 30 | 6.7 | 13.3 | - | 5.3-29.7 | 36.7 |
| `r8_lr2e-4_n250_bbench2_s1` | paraphrase | 82 | 74.4 | 75.6 | - | 65.3-83.6 | 0.0 |
| `r8_lr2e-4_n250_bbench2_s1` | entity | 92 | 82.6 | 82.6 | - | 73.6-89.0 | 0.0 |
| `r8_lr2e-4_n250_bbench2_s1` | compositional | 30 | 6.7 | 13.3 | - | 5.3-29.7 | 50.0 |

## Multi-seed aggregates (mean +/- sample SD)

No configuration has results from at least two seeds yet.

## Interpretation notes

- Report zero-shot and few-shot baselines before fine-tuned results.
- The entity split tests unseen values with familiar query templates; it is not a structural SQL holdout.
- The compositional split tests combinations such as HAVING, correlated subqueries, CASE, scalar aggregates and date grouping.
- The paraphrase split measures wording robustness; inspect gold-question ambiguity before attributing failures to the model.
- Compare multi-seed means and standard deviations before claiming a configuration is better.
- Preserve failed and regressed runs as part of the experiment record.
