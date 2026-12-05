# End-to-end evaluation: dev set, 3 runs (LLM verifier off, search grader on)

Evaluation date (today): 4 December 2026. Mean (min–max) over runs.

| Metric | Value |
|---|---|
| Questions answered correctly | 12.0 (11.0–13.0) of 15 |
| Triage (intent) accuracy | 1.00 (1.00–1.00) |
| Risk category accuracy | 0.94 (0.83–1.00) |
| Evidence recall | 0.96 (0.95–0.97) |
| Citation recall | 0.96 (0.93–1.00) |
| Facts found (share) | 0.88 (0.84–0.92) |
| Answers with a known-wrong value | 1.0 (1.0–1.0) |
| Retries (code checks) | 1.0 (0.0–2.0) |
| Median latency (4 in parallel) | 8.9 (7.8–11.0) s |

## Per question: runs answered correctly, and the most common diagnosis otherwise

| Question | Type | Correct | Failure diagnosis |
|---|---|---|---|
| dev-01 | definition | 3/3 | – |
| dev-02 | multi_part | 3/3 | – |
| dev-03 | out_of_scope | 3/3 | – |
| dev-04 | transparency | 0/3 | generation |
| dev-05 | fine | 3/3 | – |
| dev-06 | prohibited | 2/3 | generation |
| dev-07 | amendment | 3/3 | – |
| dev-08 | fine | 0/3 | generation |
| dev-09 | role | 3/3 | – |
| dev-10 | vague | 3/3 | – |
| dev-11 | scope | 3/3 | – |
| dev-12 | amendment | 2/3 | classification |
| dev-13 | amendment | 3/3 | – |
| dev-14 | obligations | 3/3 | – |
| dev-15 | role | 2/3 | evidence |
