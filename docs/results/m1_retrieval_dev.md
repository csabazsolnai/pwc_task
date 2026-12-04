# Retrieval comparison (dev_set.yaml, 13 questions)

Query = the question text as written. Matching at article/annex level.

| Method | hit@5 | recall@5 | recall@10 | MRR@10 | Median latency |
|---|---|---|---|---|---|
| keyword (ts_rank) | 0.46 | 0.34 | 0.35 | 0.30 | 3 ms |
| keyword (BM25) | 0.46 | 0.36 | 0.53 | 0.45 | 2 ms |
| dense | 0.69 | 0.55 | 0.57 | 0.65 | 52 ms |
| hybrid | 0.69 | 0.55 | 0.57 | 0.53 | 52 ms |
| hybrid, 1 chunk/article | 0.69 | 0.57 | 0.58 | 0.53 | 51 ms |
| hybrid + rerank | 0.69 | 0.55 | 0.58 | 0.69 | 6280 ms |

## Recall@5 per question

| Question | Expected | keyword (ts_rank) | keyword (BM25) | dense | hybrid | hybrid, 1 chunk/article | hybrid + rerank |
|---|---|---|---|---|---|---|---|
| dev-01 | Article 3 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| dev-02 | Annex III, Article 6, Article 16, Article 99, Article 113 | 0.40 | 0.20 | 0.20 | 0.20 | 0.40 | 0.20 |
| dev-04 | Article 50 | 0.00 | 0.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-05 | Article 99 | 0.00 | 0.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-06 | Article 5 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |
| dev-07 | Article 113 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| dev-08 | Article 99 | 0.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 |
| dev-09 | Annex III, Article 26 | 0.50 | 0.00 | 0.50 | 0.50 | 0.50 | 0.50 |
| dev-11 | Article 2 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-12 | Article 5 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-13 | Article 4 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-14 | Article 53, Article 113 | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 |
| dev-15 | Article 25, Annex III, Article 16 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
