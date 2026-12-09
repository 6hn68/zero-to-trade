# Evaluation results

All numbers below were produced on 2026-12-09 with the code in this
repository. Offline ones: `python eval/run_eval.py`.

## Buyer matching (offline)

30 fictional buyers, 2 seller profiles (`data/profile*.example.json`),
hand-graded relevance in `eval/buyer_labels.json`.

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

Hybrid uses 10% text weight. At 30% it dropped to P@5 0.90 / nDCG 0.916,
so text is kept as a tie-breaker only. Labels and rules have the same
author; expect real data to score lower.

## Inquiry extraction (offline)

20 inquiries in `data/inquiries.example.jsonl`, 75 labelled values.

|                     | precision | recall |
|---------------------|-----------|--------|
| first regex version | 0.99      | 0.92   |
| current regex       | 1.00      | 0.99   |

The fixes between the two rows (`LC`/`TT` without slash, `17.5R25`,
`40 feet`) were made while looking at these same 20, so the second row is
a training score.

## LLM pass (live, 2026-12-09)

`eval/llm_extract.py`, deepseek-flash, temperature 0, one call per
inquiry (20 calls). The guard keeps a value only if it can be found in the
inquiry text.

|                         | precision | recall |
|-------------------------|-----------|--------|
| model alone             | 0.90      | 0.81   |
| model + guard           | 0.94      | 0.81   |
| regex, model fills gaps | 0.99      | 0.99   |
| regex alone             | 1.00      | 0.99   |

The guard threw out 3 values that were not in the text. Even after that,
letting the model fill gaps added one wrong value and found nothing the
regex missed, so the LLM pass is off by default. Cost was not read from
the bill; from prompt and reply sizes it is under CNY 0.4 for the run
(upper bound, counting the full reasoning budget).

Earlier results from the previous code base are listed in
[CHANGELOG.md](../CHANGELOG.md).
