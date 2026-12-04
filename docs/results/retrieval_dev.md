# Retriever evaluation: dev set

10 queries with retrieval labels. Provisions supplied by tools (fines: Articles 99, 101; dates: Article 113) are not counted. Matching at article/annex level; top 5 results per query.

| Method | Question as query: hit@5 | recall@5 | recall@10 | MRR@10 | Planner queries: recall@5 | Latency per query |
|---|---|---|---|---|---|---|
| keyword (ts_rank) | 0.90 | 0.78 | 0.87 | 0.66 | 0.58 | 13 ms |
| keyword (BM25) | 0.80 | 0.68 | 0.78 | 0.57 | 0.68 | 2 ms |
| dense | 0.90 | 0.78 | 0.82 | 0.82 | 0.72 | 52 ms |
| hybrid | 0.90 | 0.78 | 0.83 | 0.75 | 0.72 | 52 ms |
| hybrid, 1 chunk/article | 0.90 | 0.78 | 0.83 | 0.75 | 0.75 | 50 ms |
| RAG subgraph (graded, rewrites) | 0.90 | 0.78 | 0.78 | 0.90 | 0.75 | 559 ms |

Planner queries: snapshot `eval/queries/planner_dev.json` generated 2026-12-04T17:41:09+00:00 with qwen3.5-9b (prompts f7ed5f14910a); 1.5 queries per question.

## Per query (hybrid, 1 chunk/article)

| Question | Search must find | Question as query | Planner queries | Planner's queries |
|---|---|---|---|---|
| dev-01 | Article 3 | 1.00 | 1.00 | definition of AI system Article 3(1) AI Act |
| dev-02 | Annex III, Article 6, Article 16 | 0.00 | 0.33 | obligations of providers of high-risk systems under the EU AI Act |
| dev-04 | Article 50 | 1.00 | 1.00 | obligations to inform users about AI interaction in customer service chatbots |
| dev-06 | Article 5 | 1.00 | 0.00 | _plan had no rag_search step_ |
| dev-09 | Annex III, Article 26 | 0.50 | 0.50 | obligations of deployers of high-risk AI systems under the EU AI Act<br>obligations of deployers of AI systems not classified as high-risk under the EU AI Act |
| dev-11 | Article 2 | 1.00 | 1.00 | AI Act applicability scientific research university lab exceptions Article 2(2) Article 2(3) Article 2(4) Article 2(5) Article 2(6) Article 2(7) Article 2(8) Article 2(9) Article 2(10) Article 2(11) 2 |
| dev-12 | Article 5 | 1.00 | 1.00 | prohibition deepfakes non-consensual sexual images AI Act<br>obligations providers high-risk systems AI Act |
| dev-13 | Article 4 | 1.00 | 1.00 | AI Act requirements staff AI literacy training obligations<br>AI Act effective date implementation timeline staff training |
| dev-14 | Article 53 | 1.00 | 1.00 | obligations providers general-purpose AI models<br>exemptions general-purpose AI models |
| dev-15 | Article 25, Annex III, Article 16 | 0.33 | 0.67 | obligations of deployers of high-risk AI systems<br>definition of high-risk AI system credit scoring<br>general-purpose models adaptation obligations |
