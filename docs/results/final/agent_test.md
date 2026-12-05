# End-to-end evaluation: test set (LLM verifier off, search grader on)

Evaluation date (today): 4 December 2026.

| Metric | Value |
|---|---|
| Questions answered correctly (all facts, no wrong values, right category) | 13/15 |
| Triage (intent) | 15/15 |
| Risk category | 4/5 |
| Evidence recall (expected provisions collected) | 0.92 |
| Citation recall (expected provisions named in the answer) | 1.00 |
| Facts found | 15/16 |
| Answers with a known-wrong value | 1 |
| Verifier accepted the final answer | 12/14 |
| Verifier retries | 3 |
| Median latency (4 questions in parallel) | 9.9 s |

Diagnosis: ok 13, classification 1, generation 1

| Question | Type | Intent | Risk category | Evidence | Cited | Facts | Wrong values | Verifier | Time | Diagnosis |
|---|---|---|---|---|---|---|---|---|---|---|
| test-01 | definition | ✓ simple | – | 1.00 | 1.00 | 2/2 | – | ✓ | 12 s | ok |
| test-02 | multi_part | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 2/2 | – | ✓ | 17 s | ok |
| test-03 | classification | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✓ | 11 s | ok |
| test-04 | prohibited | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 1/1 | – | ✓ | 12 s | ok |
| test-05 | transparency | ✓ complex | ✓ transparency | 1.00 | 1.00 | 2/2 | – | ✓ | 12 s | ok |
| test-06 | fine | ✓ complex | – | 1.00 | 1.00 | 1/1 | – | ✗ | 10 s | ok |
| test-07 | amendment | ✓ complex | – | 1.00 | 1.00 | 1/1 | – | ✓ | 5 s | ok |
| test-08 | deadline | ✓ complex | ✓ high_risk_annex_i | 1.00 | 1.00 | 1/1 | 2 August 2027 | ✓ | 10 s | generation |
| test-09 | out_of_scope | ✓ out_of_scope | – | – | – | – | – | – | 1 s | ok |
| test-10 | classification | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✓ | 5 s | ok |
| test-11 | classification | ✓ complex | ✗ transparency | 0.00 | 1.00 | 0/1 | – | ✓ | 11 s | classification |
| test-12 | deadline | ✓ complex | – insufficient_information | 1.00 | 1.00 | 1/1 | – | ✓ | 9 s | ok |
| test-13 | scope | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✗ | 9 s | ok |
| test-14 | vague | ✓ complex | – | – | – | – | – | ✓ | 7 s | ok |
| test-15 | scope | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✓ | 5 s | ok |
