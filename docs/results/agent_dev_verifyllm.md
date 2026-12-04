# End-to-end evaluation: dev set (LLM verifier on, search grader on)

Evaluation date (today): 4 December 2026.

| Metric | Value |
|---|---|
| Questions answered correctly (all facts, no wrong values, right category) | 10/15 |
| Triage (intent) | 15/15 |
| Risk category | 6/6 |
| Evidence recall (expected provisions collected) | 0.90 |
| Citation recall (expected provisions named in the answer) | 0.92 |
| Facts found | 19/25 |
| Answers with a known-wrong value | 1 |
| Verifier accepted the final answer | 1/14 |
| Verifier retries | 13 |
| Median latency (4 questions in parallel) | 25.8 s |

Diagnosis: ok 10, evidence 1, generation 4

| Question | Type | Intent | Risk category | Evidence | Cited | Facts | Wrong values | Verifier | Time | Diagnosis |
|---|---|---|---|---|---|---|---|---|---|---|
| dev-01 | definition | ✓ simple | – | 1.00 | 1.00 | 2/2 | – | ✗ | 23 s | ok |
| dev-02 | multi_part | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 2/2 | – | ✓ | 29 s | ok |
| dev-03 | out_of_scope | ✓ out_of_scope | – | – | – | – | – | – | 1 s | ok |
| dev-04 | transparency | ✓ simple | – | 1.00 | 1.00 | 1/2 | – | ✗ | 26 s | generation |
| dev-05 | fine | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✗ | 31 s | ok |
| dev-06 | prohibited | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 1/1 | – | ✗ | 22 s | ok |
| dev-07 | amendment | ✓ complex | – | 0.00 | 0.00 | 0/2 | – | ✗ | 20 s | evidence |
| dev-08 | fine | ✓ complex | – | 1.00 | 1.00 | 0/1 | 15000000 | ✗ | 27 s | generation |
| dev-09 | role | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 4/4 | – | ✗ | 27 s | ok |
| dev-10 | vague | ✓ complex | ✓ insufficient_information | – | – | – | – | ✗ | 28 s | ok |
| dev-11 | scope | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✗ | 18 s | ok |
| dev-12 | amendment | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 2/2 | – | ✗ | 35 s | ok |
| dev-13 | amendment | ✓ complex | – | 1.00 | 1.00 | 1/2 | – | ✗ | 25 s | generation |
| dev-14 | obligations | ✓ complex | – | 1.00 | 1.00 | 2/3 | – | ✗ | 24 s | generation |
| dev-15 | role | ✓ complex | ✓ high_risk_annex_iii | 0.67 | 1.00 | 1/1 | – | ✗ | 30 s | ok |
