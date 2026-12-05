# End-to-end evaluation: dev set (LLM verifier off, search grader on)

Evaluation date (today): 4 December 2026.

| Metric | Value |
|---|---|
| Questions answered correctly (all facts, no wrong values, right category) | 12/15 |
| Triage (intent) | 15/15 |
| Risk category | 6/6 |
| Evidence recall (expected provisions collected) | 0.97 |
| Citation recall (expected provisions named in the answer) | 1.00 |
| Facts found | 22/25 |
| Answers with a known-wrong value | 1 |
| Verifier accepted the final answer | 14/14 |
| Verifier retries | 2 |
| Median latency (4 questions in parallel) | 11.0 s |

Diagnosis: ok 12, generation 3

| Question | Type | Intent | Risk category | Evidence | Cited | Facts | Wrong values | Verifier | Time | Diagnosis |
|---|---|---|---|---|---|---|---|---|---|---|
| dev-01 | definition | ✓ simple | – | 1.00 | 1.00 | 2/2 | – | ✓ | 13 s | ok |
| dev-02 | multi_part | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 2/2 | – | ✓ | 14 s | ok |
| dev-03 | out_of_scope | ✓ out_of_scope | – | – | – | – | – | – | 1 s | ok |
| dev-04 | transparency | ✓ simple | – | 1.00 | 1.00 | 0/2 | – | ✓ | 16 s | generation |
| dev-05 | fine | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✓ | 12 s | ok |
| dev-06 | prohibited | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 0/1 | – | ✓ | 9 s | generation |
| dev-07 | amendment | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✓ | 6 s | ok |
| dev-08 | fine | ✓ complex | – minimal | 1.00 | 1.00 | 1/1 | 15000000 | ✓ | 11 s | generation |
| dev-09 | role | ✓ complex | ✓ high_risk_annex_iii | 1.00 | 1.00 | 4/4 | – | ✓ | 16 s | ok |
| dev-10 | vague | ✓ complex | ✓ insufficient_information | – | – | – | – | ✓ | 10 s | ok |
| dev-11 | scope | ✓ simple | – | 1.00 | 1.00 | 1/1 | – | ✓ | 6 s | ok |
| dev-12 | amendment | ✓ complex | ✓ prohibited | 1.00 | 1.00 | 2/2 | – | ✓ | 11 s | ok |
| dev-13 | amendment | ✓ complex | – | 1.00 | 1.00 | 2/2 | – | ✓ | 8 s | ok |
| dev-14 | obligations | ✓ complex | – | 1.00 | 1.00 | 3/3 | – | ✓ | 8 s | ok |
| dev-15 | role | ✓ complex | ✓ high_risk_annex_iii | 0.67 | 1.00 | 1/1 | – | ✓ | 12 s | ok |
