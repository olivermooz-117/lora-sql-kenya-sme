# Experiment Summary – LoRA Text-to-SQL (Kenyan SME)

Hardware target: Lenovo ThinkPad X390 Yoga (CPU only).
Base model: Qwen2.5-0.5B-Instruct.

Splits:
- **paraphrase** (`held_out`) – new wording, entities seen in training
- **entity** (`held_out_entity`) – unseen counties / products / ids
- **novel** (`held_out_novel`) – query shapes never seen in training

| Run | Split | N | Exact % | Exec % | 95% CI | Parse-fail % |
|-----|-------|---|---------|--------|--------|--------------|
| `baseline` | paraphrase | 82 | 11.0 | 26.8 | 18.4-37.3 | 22.0 |
| `baseline` | entity | 92 | 19.6 | 27.2 | 19.1-37.0 | 18.5 |
| `baseline` | novel | 10 | 20.0 | 40.0 | 16.8-68.7 | 30.0 |
| `baseline_v2` | legacy | 122 | 14.8 | 30.3 |  | 21.3 |
| `r8_lr2e-4_n250_s42` | paraphrase | 82 | 67.1 | 69.5 | 58.9-78.4 | 2.4 |
| `r8_lr2e-4_n250_s42` | entity | 92 | 81.5 | 81.5 | 72.4-88.1 | 0.0 |
| `r8_lr2e-4_n250_s42` | novel | 10 | 20.0 | 30.0 | 10.8-60.3 | 40.0 |

## Notes for the research write-up

- Always report the **zero-shot** and **few-shot** baselines first.
- Treat **entity** and **novel** as the real generalisation numbers.
- The paraphrase set mostly measures robustness to wording.
- Look for non-monotonic effects of rank (r=16 can overfit on tiny data).
- High learning rates often increase parse failures.
- Document runs that did worse than baseline or diverged – that is research.
- With ~30–80 examples per split, a difference of a few points is within noise; prefer multi-seed results.
