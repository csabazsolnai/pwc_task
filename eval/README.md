# Evaluation questions

Two sets, written before the retrieval and agent code so that the questions are not shaped by what the system already does:

| File | Size | Use |
|---|---|---|
| `dev_set.yaml` | 15 | Development: run as often as needed while improving prompts and retrieval; every change is checked against all questions for regressions. |
| `test_set.yaml` | 15 | Held out: run only at milestones and reported in the README. Failures are diagnosed and reported, not tuned away. Any fix prompted by a test failure is disclosed. |

Both sets cover the same question types: definitions, scope, risk classification, prohibited practices, roles, transparency, application dates, fines, the 2026 amendment, multi-part questions, out-of-scope questions and vague questions. Both are in English. A Hungarian set, translated from a subset of these questions, is planned, so that the same questions can be compared across the two languages.

## Format

```yaml
- id: dev-08
  type: fine                      # question type, for grouping results
  language: en
  question: We are an SME with an annual turnover of EUR 20 million. What is the maximum fine ...?
  expected:                       # what the automatic checks compare against
    intent: [complex]
    risk_category: high_risk_annex_iii   # optional
    articles: [Article 99]
    facts:
      - {kind: amount, value: 600000}
      - {kind: text, value: [six months, 6 months]}   # a list means any of these
    must_not:
      - {kind: amount, value: 15000000}
  reference: >                    # reference answer, for people reviewing failures
    Article 99(4)(e) and 99(6): ... = EUR 600,000.
  notes: ...                      # optional remarks on the question
```

## What each expected field tests

The answer is not compared with the reference text as a whole. Each field checks one part of the system, so a failure shows where it happened.

| Field | Part tested | Check |
|---|---|---|
| `intent` | `analyze` node (triage) | The triage result is one of the listed values. |
| `risk_category` | `classify_risk` tool | Exact match. `insufficient_information` means the system must not commit to a category. |
| `articles` | RAG subgraph; final answer | Recall: each provision appears in the retrieved evidence. Citation: the answer cites it. Article or annex level, e.g. `Article 99`, `Annex III`. |
| `facts` | Final answer | Each value appears in the answer. Amounts are normalised to numbers (`€60 million`, `EUR 60,000,000` and `60 000 000` all match `60000000`); dates are matched in common formats; text is matched case-insensitively. |
| `must_not` | Final answer | None of these values appears; typically pre-amendment dates or the wrong fine tier. |

The `reference` answer is used when reviewing failures by hand, and optionally by an LLM judge for completeness and faithfulness. The judge is the same local model, so its scores are biased and reported only as a secondary result.

## Ground truth

Expected answers were written from the consolidated text (CELEX `02024R1689-20260727`) and checked against it by the author, who is not a lawyer. In a real project, a legal expert would review them. Dates are evaluated as of **4 December 2026**, which the evaluation passes to the agent as "today".

The same author writes the prompts, so the held-out set is weaker than one written by a third party: the questions are known, even though test failures are not used for tuning.
