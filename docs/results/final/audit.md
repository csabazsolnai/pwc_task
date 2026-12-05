# Hand audit of the failing answers

Every answer the automatic check marked as failed, in `agent_dev_x3.json` and `agent_test_x3.json` (3 runs per set, 45 answers per set), was read against the question's reference answer and the legal text by the author. Answers marked correct were not audited.

Verdicts:
- **real**: the answer is wrong or misleading on a point the question asks about;
- **strict**: the answer is correct, but leaves out an expected detail the question did not ask for (an application date);
- **false**: the answer is correct; the check failed because of wording or because a known-wrong value is mentioned correctly, as a contrast.

## Dev set: 9 failing answers

| Question | Run | Check result | Verdict | What the answer does |
|---|---|---|---|---|
| dev-04 | 0, 1, 2 | "provider" and 2 August 2026 missing | real (3×) | Puts the Article 50(1) duty on the deployer; it is the provider's (the vendor's). No date. |
| dev-06 | 0 | 2 February 2025 missing | strict | Correct prohibition (Article 5(1)(f)); does not say since when it applies. |
| dev-08 | 0 | EUR 15,000,000 named | false | Correct (EUR 600,000); names EUR 15 million correctly as the cap the SME rule replaces. |
| dev-08 | 1 | EUR 600,000 missing | real | Applies the prohibited-practices tier: EUR 1,400,000. |
| dev-08 | 2 | EUR 15,000,000 named | real | Contradicts itself: "the maximum fine is EUR 15,000,000", then "therefore EUR 600,000". |
| dev-12 | 1 | category transparency, not prohibited | real | Explains the Article 5(1)(ba) ban correctly, but says it applies "immediately" (it applies from 2 December 2026, a date the answer attaches to transparency marking instead). |
| dev-15 | 1 | "provider" missing; Article 25 not retrieved | real | Says "you are a deployer"; changing the intended purpose to credit scoring makes them a provider (Article 25(1)(c)). |

Real 7, strict 1, false 1. Correct after the audit: 36 + 1 = **37 of 45 (82%)**.

## Test set: 8 failing answers

| Question | Run | Check result | Verdict | What the answer does |
|---|---|---|---|---|
| test-04 | 2 | 2 February 2025 missing | strict | Correct prohibition of social scoring (Article 5(1)(c)); no date. |
| test-07 | 1, 2 | "paragraphs 4 and 5" missing | false (2×) | Correct: the lower SMC cap of Article 99(6a) applies to infringements "other than Article 5", in other words. |
| test-08 | 0, 2 | 2 August 2027 named | false (2×) | Correct date (2 August 2028); names 2 August 2027 in a side note on systems already on the market. |
| test-11 | 0, 1, 2 | "narrow procedural task" missing; category transparency, not minimal | real (3×) | Concludes "not high-risk", but without the Article 6(3) exception it rests on, and wrongly adds Article 50 duties ("interacts with applicants"; it does not). |

Real 3, strict 1, false 4. Correct after the audit: 37 + 4 = **41 of 45 (91%)**.

## Real errors by stage

| Stage | Answers | Questions |
|---|---|---|
| Answer generation (evidence was complete) | 5 | dev-04 (3×), dev-08 (2×) |
| Risk classification | 4 | test-11 (3×), dev-12 |
| Retrieval | 1 | dev-15 |
