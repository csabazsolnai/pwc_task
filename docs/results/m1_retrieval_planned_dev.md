# Retrieval with planner queries (dev_set.yaml, 13 questions)

Top 5 chunks per query; recall of the expected provisions (article/annex level). The planner wrote 1.5 search queries per question on average (cached in `../docs/results/planner_queries_dev_set.json`).

| Method | Raw question, recall@5 | Planner queries, recall (union of top 5) |
|---|---|---|
| keyword (ts_rank) | 0.34 | 0.49 |
| keyword (BM25) | 0.36 | 0.67 |
| dense | 0.55 | 0.50 |
| hybrid | 0.55 | 0.71 |
| hybrid, 1 chunk/article | 0.57 | 0.74 |
| hybrid + rerank | 0.55 | 0.73 |

## Per question (planner queries)

| Question | Queries | keyword (ts_rank) | keyword (BM25) | dense | hybrid | hybrid, 1 chunk/article | hybrid + rerank |
|---|---|---|---|---|---|---|---|
| dev-01 | definition of AI system Article 3(1) AI Act | 0.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-02 | obligations for providers of high-risk AI systems<br>prohibited uses of AI systems in employment | 0.40 | 0.40 | 0.20 | 0.60 | 0.60 | 0.20 |
| dev-04 | obligations to inform users about AI interaction in customer service chatbots | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-05 | prohibited AI practices maximum fine deployer | 0.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 |
| dev-06 | Can we use an AI system that detects the emotions of our call centre staff from their voice, so that team leads can monitor their mood?
 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1.00 |
| dev-07 | postponement of high-risk AI system rules dates implementation timeline delays | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| dev-08 | obligations of deployers of high-risk AI systems<br>fines and penalties for non-compliance by deployers | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-09 | obligations of deployers of high-risk AI systems under the EU AI Act<br>obligations of deployers of AI systems not classified as high-risk under the EU AI Act | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 |
| dev-11 | AI Act applicability scientific research university lab exceptions Article 2(2) Article 2(3) Article 2(4) Article 2(5) Article 2(6) Article 2(7) Article 2(8) Article 2(9) Article 2(10) Article 2(11) 2 | 0.00 | 1.00 | 0.00 | 1.00 | 1.00 | 1.00 |
| dev-12 | prohibition deepfakes non-consensual sexual images AI Act<br>obligations providers high-risk systems AI Act | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-13 | AI Act requirements staff AI literacy training obligations<br>AI Act effective date implementation timeline staff training | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| dev-14 | obligations providers general-purpose AI models<br>exemptions general-purpose AI models | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 | 0.50 |
| dev-15 | obligations of deployers of high-risk AI systems<br>definition of high-risk AI system credit scoring | 1.00 | 0.33 | 0.33 | 0.67 | 1.00 | 0.33 |
