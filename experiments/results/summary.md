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
| `r8_lr2e-4_n250_bbench2_s2` | paraphrase | 82 | 76.8 | 78.0 | 81.7 | 67.9-85.6 | 1.2 |
| `r8_lr2e-4_n250_bbench2_s2` | entity | 92 | 82.6 | 82.6 | 82.6 | 73.6-89.0 | 1.1 |
| `r8_lr2e-4_n250_bbench2_s2` | compositional | 30 | 6.7 | 20.0 | 20.0 | 9.5-37.3 | 33.3 |
| `r8_lr2e-4_n250_bbench2_s3` | paraphrase | 82 | 72.0 | 72.0 | 79.3 | 61.4-80.5 | 7.3 |
| `r8_lr2e-4_n250_bbench2_s3` | entity | 92 | 83.7 | 83.7 | 83.7 | 74.8-89.9 | 1.1 |
| `r8_lr2e-4_n250_bbench2_s3` | compositional | 30 | 6.7 | 13.3 | 13.3 | 5.3-29.7 | 50.0 |

## Multi-seed aggregates (mean +/- sample SD)

| Configuration | Split | Seeds | Execution % | Exact % | Parse-fail % |
|---------------|-------|-------|-------------|---------|--------------|
| `r8_lr2e-4_n250_bbench2` | compositional | 1, 2, 3 | 15.6 +/- 3.8 | 6.7 +/- 0.0 | 44.4 +/- 9.6 |
| `r8_lr2e-4_n250_bbench2` | entity | 1, 2, 3 | 83.0 +/- 0.6 | 83.0 +/- 0.6 | 0.7 +/- 0.6 |
| `r8_lr2e-4_n250_bbench2` | paraphrase | 1, 2, 3 | 75.2 +/- 3.1 | 74.4 +/- 2.4 | 2.8 +/- 3.9 |

## Interpretation notes

- Report zero-shot and few-shot baselines before fine-tuned results.
- The entity split tests unseen values with familiar query templates; it is not a structural SQL holdout.
- The compositional split tests combinations such as HAVING, correlated subqueries, CASE, scalar aggregates and date grouping.
- The paraphrase split measures wording robustness; inspect gold-question ambiguity before attributing failures to the model.
- Compare multi-seed means and standard deviations before claiming a configuration is better.
- Preserve failed and regressed runs as part of the experiment record.
