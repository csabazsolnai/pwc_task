# Retriever evaluation: test set

11 queries with retrieval labels. Provisions supplied by tools (fines: Articles 99, 101; dates: Article 113) are not counted. Matching at article/annex level; top 5 results per query.

| Method | Question as query: hit@5 | recall@5 | recall@10 | MRR@10 | Planner queries: recall@5 | Latency per query |
|---|---|---|---|---|---|---|
| keyword (ts_rank) | 0.73 | 0.73 | 0.73 | 0.55 | 0.45 | 15 ms |
| keyword (BM25) | 0.73 | 0.73 | 0.73 | 0.59 | 0.59 | 2 ms |
| dense | 1.00 | 0.95 | 0.95 | 0.76 | 0.45 | 51 ms |
| hybrid | 0.82 | 0.82 | 0.95 | 0.78 | 0.59 | 53 ms |
| hybrid, 1 chunk/article | 0.82 | 0.82 | 0.95 | 0.80 | 0.59 | 51 ms |
| RAG subgraph (graded, rewrites) | 0.91 | 0.86 | 0.86 | 0.80 | 0.41 | 415 ms |

Planner queries: snapshot `eval/queries/planner_test.json` generated 2026-12-05T15:32:58+00:00 with qwen3.5-9b (prompts f7ed5f14910a); 1.1 queries per question.

## Per query (hybrid, 1 chunk/article)

| Question | Search must find | Question as query | Planner queries | Planner's queries |
|---|---|---|---|---|
| test-01 | Article 3 | 1.00 | 1.00 | difference between provider and deployer definitions AI Act obligations roles responsibilities |
| test-02 | Annex III, Article 6 | 0.00 | 0.50 | obligations of providers of high-risk systems credit scoring |
| test-03 | Annex III | 1.00 | 0.00 | _plan had no rag_search step_ |
| test-04 | Article 5 | 1.00 | 1.00 | obligations prohibitions social scoring access to public services high risk AI system<br>definition high risk AI system Annex III |
| test-05 | Article 50 | 1.00 | 1.00 | obligations of deployers of limited-risk systems regarding disclosure and transparency<br>obligations of deployers of high-risk systems regarding disclosure and transparency |
| test-08 | Article 6 | 1.00 | 1.00 | obligations providers high-risk systems third-party conformity assessment medical devices |
| test-10 | Annex III | 1.00 | 0.00 | _plan had no rag_search step_ |
| test-11 | Article 6 | 1.00 | 0.00 | obligations for providers of high-risk AI systems<br>exemptions or specific rules for AI systems used in employment recruitment |
| test-12 | Article 111 | 1.00 | 1.00 | obligations for high-risk AI systems already on the market before the application date |
| test-13 | Article 2 | 1.00 | 1.00 | AI Act applicability free and open-source licence |
| test-15 | Article 2 | 0.00 | 0.00 | obligations of providers of AI systems not classified as high-risk or unacceptable risk |
