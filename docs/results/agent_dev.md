# End-to-end evaluation: dev set (LLM verifier off, search grader on)

Evaluation date (today): 4 December 2026.

| Metric | Value |
|---|---|
| Questions answered correctly (all facts, no wrong values, right category) | 13/15 |
| Triage (intent) | 15/15 |
| Risk category | 6/6 |
| Evidence recall (expected provisions collected) | 0.93 |
| Citation recall (expected provisions named in the answer) | 0.93 |
| Facts found | 24/25 |
| Answers with a known-wrong value | 1 |
| Verifier accepted the final answer | 10/14 |
| Verifier retries | 5 |
| Median latency (4 questions in parallel) | 14.5 s |

Diagnosis: ok 13, generation 2

| Question | Type | Intent | Risk category | Evidence | Cited | Facts | Wrong values | Verifier | Time | Diagnosis |
|---|---|---|---|---|---|---|---|---|---|---|
| dev-01 | definition | ✓ simple | – | 1.00 | 1.00 | 2/2 | – | ✓ | 15 s | ok |
| dev-02 | multi_part | ✓ complex | ✓ high_risk_annex_iii | 0.80 | 0.80 | 2/2 | – | ✓ | 22 s | ok |
| dev-03 | out_of_scope | ✓ out_of_scope | – | – | – | – | – | – | 1 s | ok |
| dev-04 | transparency | ✓ simple | – | 1.00 | 1.00 | 1/2 | – | ✓ | 13 s | generation |
| dev-05 | fine | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✓ | 13 s | ok |
| dev-06 | prohibited | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 1/1 | – | ✓ | 15 s | ok |
| dev-07 | amendment | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✗ | 14 s | ok |
| dev-08 | fine | ✓ complex | – | 1.00 | 1.00 | 1/1 | 15000000 | ✗ | 34 s | generation |
| dev-09 | role | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 4/4 | – | ✗ | 22 s | ok |
| dev-10 | vague | ✓ complex | ✓ insufficient_information | – | – | – | – | ✗ | 19 s | ok |
| dev-11 | scope | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✓ | 9 s | ok |
| dev-12 | amendment | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 2/2 | – | ✓ | 14 s | ok |
| dev-13 | amendment | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✓ | 10 s | ok |
| dev-14 | obligations | ✓ complex | – | 1.00 | 1.00 | 3/3 | – | ✓ | 15 s | ok |
| dev-15 | role | ✓ complex | ✓ high_risk_annex_iii | 0.33 | 0.33 | 1/1 | – | ✓ | 16 s | ok |
