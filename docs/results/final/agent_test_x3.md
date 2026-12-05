# End-to-end evaluation: test set, 3 runs (LLM verifier off, search grader on)

Evaluation date (today): 4 December 2026. Mean (min–max) over runs.

| Metric | Value |
|---|---|
| Questions answered correctly | 12.3 (11.0–13.0) of 15 |
| Triage (intent) accuracy | 1.00 (1.00–1.00) |
| Risk category accuracy | 0.80 (0.80–0.80) |
| Evidence recall | 0.92 (0.92–0.92) |
| Citation recall | 1.00 (1.00–1.00) |
| Facts found (share) | 0.88 (0.81–0.94) |
| Answers with a known-wrong value | 0.7 (0.0–1.0) |
| Retries (code checks) | 2.3 (2.0–3.0) |
| Median latency (4 in parallel) | 9.1 (8.5–9.9) s |

## Per question: runs answered correctly, and the most common diagnosis otherwise

| Question | Type | Correct | Failure diagnosis |
|---|---|---|---|
| test-01 | definition | 3/3 | – |
| test-02 | multi_part | 3/3 | – |
| test-03 | classification | 3/3 | – |
| test-04 | prohibited | 2/3 | generation |
| test-05 | transparency | 3/3 | – |
| test-06 | fine | 3/3 | – |
| test-07 | amendment | 1/3 | generation |
| test-08 | deadline | 1/3 | generation |
| test-09 | out_of_scope | 3/3 | – |
| test-10 | classification | 3/3 | – |
| test-11 | classification | 0/3 | classification |
| test-12 | deadline | 3/3 | – |
| test-13 | scope | 3/3 | – |
| test-14 | vague | 3/3 | – |
| test-15 | scope | 3/3 | – |
