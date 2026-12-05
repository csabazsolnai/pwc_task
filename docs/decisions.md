# Decisions and problems log

Changes to the design made during the build, and problems found along the way, with how they were handled. Newest last.

## 1. LLM: Qwen3.5-9B instead of Qwen3-8B (M0)

**Context:** the design named Qwen3-8B. When pinning versions, newer Qwen releases were available.

**Options within ~21 GB of free VRAM (RTX 4090, 24 GB, ~3 GB used by the desktop):**

| Model | Weights | Verdict |
|---|---|---|
| Qwen3.5-9B (Apache-2.0) | 19.3 GB in BF16, ~10 GB with FP8 | chosen |
| Qwen3.5-27B GPTQ-Int4 | 30 GB on disk | too large |
| Qwen3.5-35B-A3B GPTQ-Int4 (MoE) | 24 GB | too large |
| Qwen3.6 / 3.8 / Qwen4 | 27B and up | too large |

**Decision:** Qwen3.5-9B, quantized to FP8 by vLLM at load time (`--quantization fp8`), text-only (`--language-model-only`), thinking off by default. FP8 halves weight memory with small quality loss and leaves room for the KV cache, which concurrency in the load test needs. Pinned to revision `c202236`.

**Download problem:** the Hugging Face CLI stalled twice using the Xet transfer protocol, and was slow over plain HTTP (under 1 MB/s) while a direct request ran at about 10 MB/s. The last shard was fetched in 8 parallel byte ranges and checked against its SHA-256. If the vLLM container's own first download stalls, set `HF_HUB_DISABLE_XET=1`.

## 2. Thinking mode off (M0)

The model check (`scripts/check_model.py`: triage and planning on 5 sample questions, results in `docs/results/`) was run with Qwen3.5's thinking mode off and on, with the same prompts:

| Thinking | Passed | Total latency | Completion tokens |
|---|---|---|---|
| off | 2/5 | 10.8 s | 628 |
| on | 2/5 | 126.1 s | 8,401 |

Same failures, about 12× slower and 13× more tokens with thinking on. Every response matched its JSON schema in both runs (guided decoding). **Decision:** thinking off. It may be retried later for `classify_risk` only, if the evaluation shows classification errors.

## 3. Prompt revision, and why some arguments must be set in code (M0)

The failures with thinking off were prompt gaps: the planner treated `classify_risk` as if it returned the obligations and skipped `rag_search`; it skipped `calculate_fine` for a question about fines; and triage wrote the string "unknown" where null was expected. The prompts now say what each tool returns and when each is required, and that nothing may be guessed. Result: 3/5, at about the same latency (13.4 s).

Two problems remain:

1. **Wrong fine tier.** For a CV screener (high-risk), the planner chose `violation: prohibited_practice`, the €35M / 7% tier, instead of the tier for breaching high-risk obligations. It also fixed `get_deadline` to `high_risk_annex_iii` before the classification had run. **Fix in the design:** when a plan contains `classify_risk`, the `execute` node derives the deadline category and the fine tier from the classification result in code, and ignores what the planner wrote. The LLM decides which tools to call; code decides values that follow from other results.
2. **Intent for "do we need to tell customers it's an AI?"** is `simple` rather than the expected `complex`. A single Article 50 lookup answers it, so the simple path is acceptable here; the expectation is left strict to keep track of it.

Caveat: five questions are enough to catch gross problems, not to tune prompts. The 15-question evaluation set, written separately, is the real test of whether these prompt changes generalise.

## 4. Parser lost 10% of the text; chunking along the act's structure (M1)

**Problem:** the first parser kept only the numbered block of each paragraph. In the EUR-Lex XHTML, a paragraph often continues in unnumbered sibling blocks (further subparagraphs), and annex points are followed by unnumbered text. These were silently dropped: about 6,000 of 60,000 words (Article 43 kept 437 of its 1,071 words). It was found by comparing word counts of the parsed provisions with the source, per article.

**Fix:** each numbered paragraph or point now takes all following siblings up to the next number. A test (`test_no_text_is_lost`) now checks the totals. Annexes use four different layouts (sections with headings, numbered points, unnumbered bullets, plain text), each handled explicitly, and lists are kept as indented lines instead of being flattened.

**Corpus after the fix** (`docs/results/corpus_stats.md`): 635 provisions (571 article paragraphs, 64 annex points or sections), about 76,000 tokens with the Qwen tokenizer; 103 provisions changed by Regulation (EU) 2026/1744. Paragraphs are short (median 73 tokens), a few are very long (Article 3, the definitions, about 3,700).

**Chunking decision: search small, read big.** Chunks follow the act's structure, not a fixed window: one chunk per paragraph, annex point or section. Provisions over 400 tokens are split at their top-level list items into pieces of about 150 tokens, repeating the opening line (Article 3 becomes 2–3 definitions per chunk; Article 5(1) a few prohibited practices per chunk). Each chunk is embedded with a heading such as "Article 5(1), points (c)–(e) — Prohibited AI practices". Result: 738 chunks, median 109 tokens (bge-m3), maximum 626. Chunks are used for search and reranking; the model reads the whole surrounding article (up to about 1,500 tokens, otherwise neighbouring chunks), with the matched part marked for precise citations.

**Context budget:** the model supports 262k tokens, but vLLM is configured for 16k per request, and the GPU's KV cache holds about 111k tokens across concurrent requests. Sending the whole act (~76k tokens) in every prompt would allow about one request at a time and make every call slow, so retrieval is needed even for a corpus this small. About 14k tokens per answer are available for evidence.

## 5. Retrieval: BM25 instead of Postgres ranking, hybrid search, no reranker in the MVP (M1)

Measured on the 13 development questions that list expected provisions (`scripts/eval_retrieval.py`, `scripts/eval_retrieval_planned.py`; reports in `docs/results/m1_*`). Recall is at article/annex level, top 5 chunks per query.

**Keyword search needed real BM25.** Postgres `ts_rank` has no inverse document frequency, so matches on "AI" or "system" (present in most chunks) counted as much as rare terms. With it, the hybrid scored *below* dense search alone: reciprocal rank fusion rewards chunks that both lists rank, and the weak keyword list pulled in noise (Article 25(4) at keyword rank 2 + dense rank 5 outscored Article 50(1) at dense rank 1). Keyword search is now BM25, computed in memory over Postgres' stemmed lexemes (~740 chunks): recall@10 0.35 → 0.53, MRR 0.30 → 0.45.

**The query matters more than the method.** Using the question text as the query, dense search alone was best (recall@5 0.55); four questions failed with every method because their wording does not match the law's ("What counts as an AI system?" puts the definition at rank 19; "definition of an AI system" at rank 1). With the planner's focused queries (1.5 per question):

| Method | Question as query | Planner queries |
|---|---|---|
| keyword (ts_rank) | 0.34 | 0.49 |
| keyword (BM25) | 0.36 | 0.67 |
| dense | 0.55 | 0.50 |
| hybrid (BM25 + dense + exact article lookup) | 0.55 | **0.71** |
| hybrid + reranker | 0.55 | 0.73 |

**Decision:** hybrid retrieval. The planner's queries often name articles ("Article 3(1)") or use the law's terms, which exact lookup and BM25 catch and dense search misses.

**Reranker off by default.** bge-reranker-v2-m3 on CPU takes 6.7 s per query (20 candidates; still 1.9 s with 10 candidates of 256 tokens) for +0.02 recall. The agent searches several times per question, so this would dominate latency. Kept as a setting (`RETRIEVAL_RERANK`); moving it to the GPU is a candidate optimization for the load-test phase.

**Planner problems seen here, to handle in the graph:**
- For dev-06 ("can we use emotion recognition on staff?") the plan had no `rag_search` step despite the prompt rule, so nothing would be retrieved to cite. The graph will add a search step to any plan without one (rule enforced in code, as with the fine tier in entry 3).
- For dev-11 the planner produced a looping query ("Article 2(2) Article 2(3) … Article 2(11) 2"). Separately, one planning call earlier ran away for ~7,500 tokens inside a JSON string: guided decoding guarantees the format, not the length. Every call now has a token limit (truncation raises an error) and text fields have maximum lengths in the schema, which the decoder enforces.

Caveat: 13 questions; one question moves recall by ~0.08, so only large differences mean anything.

**Follow-up: is 0.71 recall good enough?** Every expected provision missed with the planner's queries was traced (query, top 5, rank of the expected provision):

| Missed | Cause | Covered by |
|---|---|---|
| dev-02: Articles 99, 113 | No query asked: fines and dates are tool steps | `calculate_fine`, `get_deadline` |
| dev-14: Article 113 | No query asked: dates are a tool step | `get_deadline` |
| dev-09: Annex III | No query asked: the risk category is a tool step | `classify_risk` |
| dev-15: Article 16 | Query asked about deployer duties; the answer is that the user became a provider. Fixed by the change below | — |
| dev-07: Article 113 | Vocabulary: the question says "postponed", Article 113 only lists dates (rank > 50) | `get_deadline`; query rewriting |
| dev-06: Article 5 | The plan had no search step; with the raw question, Article 5 ranks 14th behind four other emotion-recognition provisions (Articles 3, 50(3), Annex III point 1) | search step added in code; query rewriting |

So the metric understates retrieval: it expects every provision the final answer should cite, including those the tools supply. Where a query asked for a topic, retrieval found the right article in all cases but one (dev-06), and that miss shows the real limit of similarity search on a law: many provisions are about the same topic, and which one *decides* the question is a reasoning step, not a similarity one.

One genuine improvement came out of it: four of five slots for one query were chunks of Article 5(1). Since the whole article is read anyway, the top results now keep one chunk per article: 0.71 → 0.74 (dev-15 complete). Taking 8 articles instead of 5 added nothing. The end-to-end evaluation, which also credits provisions cited from tool results, is the measure that matters.

## 6. A dedicated retriever evaluation with its own labels (M1)

**Problem:** the retrieval scores above used each question's `articles` list, which was written for the *final answer*. Some of those provisions are supplied by tools, not by search (fines, application dates), so the retriever was marked wrong for not finding what nobody asked it to find.

**Change:** each question now has a `retrieval` list: the provisions search is responsible for, i.e. `articles` minus fines (Articles 99, 101) and dates (Article 113). `aiact eval retrieval` scores search against these, in two query modes: the question text, and a committed snapshot of the planner's search queries (regenerated only on request, so a planner change cannot silently move the retriever's score). The other evaluations (triage, planning, classification, end to end) will follow the same pattern, each with its own labels.

**Result on the development set** (10 questions with retrieval labels; `docs/results/retrieval_dev.md`): hybrid retrieval with one chunk per article reaches recall@5 0.78 with the planner's queries (0.55 with the question as the query). All remaining misses are classification criteria (Article 5, Article 6, Annex III) in plans that left classification to `classify_risk` or had no search step. Whether those provisions are search's job or `classify_risk`'s (which fetches them by reference) is left open until that tool exists; the stricter labels are kept until then.

Regenerating the planner's queries changed some of them (dev-02 went from two queries to one), although temperature is 0: the schema's new length limits change the constrained decoding. This is why the snapshot is frozen.

## 7. Retrieval improvements: a larger query set, chapter context, generated questions (M1)

Time-boxed to one evening; the agent is the priority.

**A larger, planner-independent retrieval set.** The 10 development questions with retrieval labels are too few: one question moves recall by 0.1. `eval/retrieval_set.yaml` has 42 hand-written queries (user-style questions and short search-style queries) with the provision each must find; every label was checked against the provision's title in the corpus. The queries were written before the generated questions below, independently of them.

**Chapter and section titles in the indexed text** ("CHAPTER III - HIGH-RISK AI SYSTEMS › SECTION 3 - Obligations of providers and deployers…"): no measurable effect (42-query set: recall@5 0.95 before and after). Kept as harmless context.

**Generated questions per chunk (doc2query).** At ingestion, the LLM writes three everyday-language questions each chunk answers ("Who can file a complaint if they believe the rules are being broken?" for Article 85); they are indexed with the chunk but never shown to the answering model. Generation for 738 chunks took 69 s with 16 concurrent requests. Cached in `data/generated/chunk_questions.json` (committed), so ingestion is reproducible without the LLM.

| Hybrid, one chunk per article | Before | With generated questions |
|---|---|---|
| Development set, question as query: recall@5 | 0.55 | 0.78 |
| Development set, question as query: hit@5 | 0.60 | 0.90 |
| Development set, planner queries: recall@5 | 0.78 | 0.75 |
| 42 search queries: recall@5 / MRR@10 | 0.95 / 0.87 | 0.95 / 0.90 |

The generated questions close most of the vocabulary gap for user-phrased queries, which matters for the simple path (one search, no planner) and for query rewriting; for already-focused queries they are neutral (the 0.03 drop is one question). Remaining misses on the 42-query set: Article 85 ("complain to an authority") and Annex I ("which product safety laws").

**Not done, and why:** the reranker on GPU (moved to the load-test phase as an optimization), cross-reference expansion and definition lookup (smaller expected gains than the agent work still to do).

## 8. The RAG subgraph: LLM grading trades a little recall for much less noise (M1)

The subgraph (`src/aiact/rag/graph.py`): `prepare_query → retrieve → grade → (rewrite and retry | expand)`. The grader marks which results are relevant and whether they suffice; irrelevant results are dropped; weak results trigger one rewritten query in the Act's vocabulary; relevant chunks are expanded to their articles. Its control flow is unit-tested with a scripted LLM and fake search (`tests/test_rag_graph.py`).

Measured as a retrieval method (`aiact eval retrieval --subgraph`):

| | Hybrid, 1 chunk/article | RAG subgraph |
|---|---|---|
| 42 search queries: recall@5 / MRR | 0.95 / 0.90 | 0.93 / 0.90 |
| Development set, question as query: recall@5 / MRR | 0.78 / 0.75 | 0.78 / 0.90 |
| Development set, planner queries: recall@5 | 0.75 | 0.75 |
| Passages per search | 5 | ~2 (1.8–2.1) |
| Latency per search | ~50 ms | ~0.5 s |

The grader removes about 60% of the passages the answering model would read, keeps recall within one query (it dropped Article 57 for "What is an AI regulatory sandbox?", keeping the definition in Article 3 instead), and puts relevant results first. The cost is one LLM call per search. Kept on; `RAG_GRADER=none` switches it off, for an ablation and as a load-test lever. Known grader error: for "Can individuals complain to an authority?" it accepted Article 89(2) (complaints by downstream providers) as sufficient, so no retry happened.

## 9. Tools: tables pinned to the corpus; a checklist classifier (M2)

**`get_deadline` and `calculate_fine`** are code, not LLM calls: dates and arithmetic must be exact. Each table entry quotes the sentence of the Act it relies on, and a test checks every quote against the parsed corpus, so a mistyped date or amount fails the tests. Fine tiers follow Article 99(3)–(5); "whichever is higher" for undertakings, "whichever is lower" for SMEs (99(6), all tiers) and SMCs (99(6a), added by Regulation (EU) 2026/1744, tiers 4 and 5 only). Worked examples from the evaluation sets (e.g. 3% of EUR 2 billion = EUR 60 million; SME with EUR 20 million: EUR 600,000) are unit tests. Both tools return the text of their source provisions as evidence, fetched by reference.

**`classify_risk`**: the LLM fills a factual checklist (Article 5 practice, Annex I product, Annex III area, Article 6(3) exception, profiling, Article 50 triggers) with Article 5(1), Article 6, Annex III and Article 50 in its prompt (~4,000 tokens); code applies the legal decision order. Development on eight hand-made descriptions:

| Iteration | Correct categories | Problem found |
|---|---|---|
| `enough_information` as the first field | 0/8 | The model wrote "not enough information" as its first token, before reasoning, for every system |
| Reasoning first, judgement last | — | Transparency given as a list: all five options ticked every time |
| One field per transparency trigger; hedging overridden by concrete findings | 6/8 | Article 5 point mostly "a" (first option) |
| Thinking mode on | (aborted) | 70+ s and ~5,000 tokens per call; one call exceeded 6,000 tokens |
| Options named by meaning instead of letter | 6/8 | Prohibited recognised, but the specific point still unreliable; "interacts with people" ticked for nearly everything |

**Decision:** keep the last version, thinking off (~3.5 s per call). Because the specific Article 5 point is unreliable, the tool's summary does not name it; the answering model gets the text of Article 5 instead. Known errors: fraud detection is classed as insufficient information (expected minimal); a CV-reformatting tool as transparency (expected minimal, because of the spurious "interacts with people"). Classification accuracy on the evaluation questions is measured end to end (risk-category column).

## 10. The main graph: first runs, and what code had to take over (M2)

`analyze → (plan) → execute ⟲ → synthesize → verify ⟲` (`src/aiact/agent/graph.py`); routing functions, plan rules, evidence merging and the answer checks are unit-tested without the LLM (`tests/test_agent_graph.py`). First runs (`aiact ask`):

| Question | Path | Time | Result |
|---|---|---|---|
| GDPR retention | out of scope | 1.3 s | fixed reply |
| "What counts as an AI system?" | simple: one search, no planner | 17 s | correct definition; verifier caught a wrong claim (the personal-use exclusion belongs to "deployer"); the rewrite fixed it only partly |
| CV screener, launch March 2027, EUR 2bn turnover | complex: classify, deadline, fine, search | 29 s | high-risk (Annex III 4(a)), 2 December 2027, EUR 60 million, and the Article 111(2) transition for systems launched earlier |

**Code took over three things the LLM got wrong:**
1. The planner chose the wrong fine tier (prohibited practice, EUR 35M/7%) and deadline category (Annex I) for the CV screener in both runs. `execute` takes both from the classification result instead (as planned after entry 3).
2. The answering model said a March 2027 launch "falls after" 2 December 2027. Date comparison moved to code: triage extracts a planned date into the profile, and `get_deadline` states whether it is before or after each application date. With that, the answer explained the Article 111(2) transition correctly.
3. The answer named Article 49 from memory; the code check (every named provision must be among the sources) caught it.

**The LLM verifier is noisy.** It read "EUR 15M or 3%, whichever is higher" as a EUR 15M cap and flagged a correct EUR 60M, and wrote sentences instead of search queries for missing information, causing a retry of ~10 s. The prompt now says tool results are authoritative and asks for short queries; duplicate retry searches are removed. It also caught a real error (above). Whether it helps on balance is measured in the evaluation (`VERIFY_LLM=false` for the comparison).

## 11. End-to-end evaluation: the LLM verifier goes, dates become a plan rule, results need repeated runs (M2)

`aiact eval agent` runs the whole agent and scores intent, risk category, evidence recall, citations, facts and known-wrong values, with a diagnosis per question (`docs/results/agent_*`).

**First run (dev set, LLM verifier on): 8/15 correct.** Two problems stood out:
1. **The LLM verifier rejected 14 of 14 answers**, so every answer was written twice. With the same code, verifier on vs off: correct 10/15 vs 11/15, facts 19/25 vs 21/25, median latency 25.8 s vs 14.6 s. No sign that it helps; it costs 43% of the latency. **Off by default** (`--verify-llm` to compare). The code checks (citations, provisions named from memory, ungrounded amounts) still run and still trigger the one retry.
2. **Dates were missing** in five answers: the planner omitted `get_deadline`, even for "since when?". New code rule: a plan with a classification, or a question about time ("when", "since", "deadline", "postponed", ...), gets a `get_deadline` step; without a classification it returns all application dates. The rule also applies on the simple path, which skips the planner (dev-07 "were the high-risk rules postponed?" took that path). A first version silently failed: an edit to the deadlines module did not apply, and `get_deadline("all")` returned "unknown category" until a trace showed it; a test now covers it.

**Run-to-run variance.** With identical code, one run scored 11/15 and the next 8/15: vLLM is not deterministic under concurrent batching even at temperature 0, and the classifier in particular flips (dev-06: "prohibited" in one run, "transparency" in another). Single runs of 15 questions cannot separate a 1–3 question change from noise, so `--repeat N` reports mean and range and how often each question was correct.

**Current result (dev set, 3 runs; `docs/results/agent_dev_x3.md`):** 12.0 of 15 correct (11–13); triage 100%; risk category 0.89; evidence recall 0.95; citation recall 0.94; facts 91%; median latency 13.8 s (4 questions in parallel). Consistent failures: dev-04 (a fact missing on the simple path), dev-06 (classifier instability), dev-08 (mentions the general EUR 15 million cap next to the correct EUR 600,000; the question's note says to treat this as a warning, the scorer is strict).

## 12. Load test: baseline vs. LLM verifier off (M2)

`aiact loadtest --levels 1:20,4:100,8:100`: 220 questions from the dev, test and retrieval sets (fixed order, seed 0) against the HTTP API; vLLM (Qwen3.5-9B FP8) on one RTX 4090; embedder and reranker on CPU. Reports: `docs/results/loadtest_baseline.md`, `docs/results/loadtest_noverify.md`.

| Concurrency | p50 | p95 | Throughput | Errors |
|---|---|---|---|---|
| 1 | 14.2 → 7.4 s | 27.1 → 17.2 s | 4.1 → 6.6/min | 0 → 0 |
| 4 | 15.7 → 9.5 s | 28.3 → 17.4 s | 14.1 → 23.4/min | 10 → 0 |
| 8 | 21.7 → 13.0 s | 37.3 → 21.7 s | 20.4 → 35.9/min | 6 → 0 |

(before → after: LLM verifier off, plus the two fixes below)

**Errors in the baseline** were bugs, not capacity limits: 8 requests crashed in the answer check (an amount regex matched across a line break, `float("750000\n4")`; fixed, with a regression test), the rest were idle keep-alive connections closed by the server (uvicorn's 5 s default) as the client reused them; keep-alive is now 120 s.

**Bottleneck: generating the answer.** `synthesize` takes 61–67% of request time; triage 13%, classification 6–12%, planning 5–6%, search grading 5–6%, retrieval 1–2%, the code tools ~0%. One request generates about 62 tokens/s, so a ~300-token answer alone takes ~5 s. Under concurrency vLLM batches requests (generation 62 → 228 → 360 tokens/s at 1 → 4 → 8 in flight) and never queued more than one request, with at most 39% of the KV cache used: the GPU is not saturated at 8, but each request slows as the batch grows (p50 7.4 → 13.0 s).

Median latency by route (4 in flight): out of scope 1.3 s, simple 8.3 s, complex 14.9 s.

## 13. Speculative decoding with the model's MTP layer: enabled (M2)

The load test showed answer generation as the bottleneck (61–67% of request time, ~62 tokens/s per request). Qwen3.5-9B ships with a multi-token-prediction (MTP) layer, trained with the model to predict further tokens; vLLM uses it as a built-in draft: the layer proposes 2 tokens, the model verifies them in one forward pass and keeps those it agrees with. No second model is needed. Alternatives considered (shorter answers, parallel plan steps, fewer LLM calls, a smaller model for small steps, caching, more hardware) are compared in the README.

**Generation benchmark** (three fixed answer prompts, one at a time): 68 → 106–115 tokens/s (1.6×); 2.4 tokens per verification step, 70% of drafted tokens accepted.

**Outputs are not bit-identical.** In theory greedy speculative decoding reproduces the model's choices; in practice the batched verification pass uses different GPU kernels, and the tiny numerical differences decide near-ties differently ("They must…" vs "Deployers must…"); the text then continues differently. MTP itself is deterministic (two runs identical). So quality was measured, not assumed:

| Dev set, 3 runs | Without MTP | With MTP |
|---|---|---|
| Fully correct | 12.0 (11–13) | 11.3 (11–12) |
| Facts found | 0.91 | 0.91 |
| Evidence / citation recall | 0.95 / 0.94 | 0.97 / 0.97 |
| Risk category accuracy | 0.89 | 0.78 |

Within the noise, except one consistent change: dev-12 (nude-image app) was classified "prohibited" in 3/3 runs without MTP and in 0/3 with it. The classifier was already unstable on near-ties (dev-06 flips either way); MTP's numerics moved this one.

**Load test** (same 220 questions as entry 12; `docs/results/loadtest_mtp.md`):

| Concurrency | p50 | p95 | Throughput |
|---|---|---|---|
| 1 | 7.4 → 5.0 s | 17.2 → 10.6 s | 6.6 → 9.7/min |
| 4 | 9.5 → 6.9 s | 17.4 → 13.3 s | 23.4 → 31.5/min |
| 8 | 13.0 → 9.1 s | 21.7 → 17.1 s | 35.9 → 47.8/min |

**Costs:** the KV cache shrinks by 26% (82,700 instead of 111,400 tokens; peak use at 8 concurrent requests 63% instead of 39%); `max-num-seqs` must be lowered to 64, because with the MTP layer loaded the default 256 exceeds the model's state-cache slots (vLLM refused to start).

**Decision:** enabled. 27–38% lower latency and a third more throughput outweigh one classification flip in a classifier already known to be unstable; that instability is the thing to fix.

## 14. The LLM verifier, re-checked over repeated runs; a correction to entry 13

Entry 11's verifier comparison used single runs, made before the run-to-run variance was known. Re-run with 3 runs each, both with MTP (`docs/results/agent_dev_x3_mtp.md`, `docs/results/agent_dev_verifyllm_x3.md`):

| Dev set, 3 runs | LLM review off | LLM review on |
|---|---|---|
| Fully correct | 11.3 (11–12) | 11.0 (10–12) |
| Facts found | 0.91 | 0.89 |
| Citation recall | 0.97 | 0.94 |
| Rewrites triggered | 6.0 | 13.7 |
| Median latency (4 in parallel) | 12.0 s | 18.4 s |

No measurable quality benefit, 53% more latency; the review still asks for a rewrite on nearly every question. The decision stands: answers are grounded by the deterministic code checks (citations exist, provisions come from the sources, amounts are found in tool results or sources), which remain on. By hand, the LLM review was once seen catching a real error (entry 10); its problem is precision, not that it never finds anything.

**Correction to entry 13:** with the LLM review on, dev-12 was classified correctly in 2 of 3 runs, also with MTP. Classification happens before `verify`, so the review cannot affect it: the "consistent" 0/3 attributed to MTP was more likely the classifier's run-to-run instability showing up three times in a row. Risk-category accuracy is therefore only meaningful as a range over runs (0.78–0.94 across these six MTP runs).

## 15. Peak capacity: ~60 questions per minute, limited by KV-cache memory

Load test of the final configuration at 16 and 32 questions in flight (`docs/results/loadtest_mtp_high.md`), continuing entry 13's 1/4/8:

| In flight | Throughput | p50 | p95 | vLLM running (mean / max) | Waiting (max) | KV cache (max) |
|---|---|---|---|---|---|---|
| 8 | 47.8/min | 9.1 s | 17.1 s | 7.1 / 8 | 1 | 63% |
| 16 | 62.0/min | 14.1 s | 26.3 s | 12.9 / 16 | 5 | 100% |
| 32 | 59.7/min | 26.5 s | 50.5 s | 13.0 / 20 | 20 | 100% |

Throughput plateaus at ~60 questions per minute from about 16 in flight; beyond that latency grows with no gain (p50 doubles from 16 to 32). The limit is GPU memory for the KV cache: it is full at 16 and 32, vLLM keeps ~13 requests running and queues the rest, and generation stays at ~610 tokens/s. MTP's 26% cache cost (entry 13) is the trade-off here: free speed at low load, the binding constraint at peak load. Ways to raise the peak: an FP8 KV cache (`--kv-cache-dtype fp8`, about twice the capacity; quality to be checked), a larger GPU-memory share for vLLM (0.70 now; the rest is mostly the desktop), shorter prompts (a smaller evidence budget), more GPUs or replicas.

## 16. Streaming, UI tests and Docker

**Streaming.** The answer is generated last and takes about two thirds of a question's time (entry 12), so the UI streams it: `synthesize` sends each token through LangGraph's custom stream (`get_stream_writer`), and `POST /ask/stream` forwards the steps and tokens as NDJSON. On a simple question the first word appears after ~1.5 s instead of the full answer after ~5 s. A rewrite after a failed check starts a new answer (`answer_start` with `attempt: 2`), and the UI clears the draft.

**A false alarm in the code checks.** Answers citing Article 6(2) were rejected when only Annex III was among the sources, although Annex III's own text names Article 6(2). Provisions named inside a source's text now count as grounded.

**Tests for the UI and API, without a GPU.** The UI runs headless in Streamlit's AppTest against a recorded event stream of a real question; the API's streaming contract is tested with the real agent graph and a scripted LLM and search. Both were checked by breaking the code on purpose (not clearing a rewritten draft, dropping the token events, not catching errors): the tests fail.

**Docker.** One image for ingest, API and UI (CPU torch, no virtualenv, non-root); vLLM and Postgres use their official images. Compose starts them in order with health checks: Postgres → `ingest` (one-off, must succeed) → API (needs vLLM healthy) → UI. Restart policies were added after the containers did not come back after a reboot. Checked: a fresh ingest in an empty project produced the same index fingerprint and identical vectors, and the retrieval evaluation run inside the container reproduced the committed results exactly (only timings differ).

## 17. The check fix, measured: 20–25% faster under load

The fresh-clone check (commit `5cc3039`: clone, `docker compose up --build`, every README step, both reproduce scripts) reproduced the quality results within run-to-run range, but the load test came out 20–25% faster than entry 15. The only change in between that affects the work per question is entry 16's fix of the provision check. The load test confirms it (`docs/results/loadtest_checkfix*.md`, 4 in flight, compared with `loadtest_mtp.md`):

| | Before the fix (entry 13) | After |
|---|---|---|
| LLM calls per question | 5.7 | 4.9 |
| Mean time writing answers | 4.8 s | 3.6 s |
| p50 / p95 | 6.9 / 13.3 s | 5.4 / 11.3 s |
| Generated tokens/s (vLLM) | 321 | 317 |

Generation speed is unchanged, so the GPU behaved the same: the gain is fewer rewrites, as in the end-to-end evaluation (rewrites per 15 questions: 6.0 → about 1). Peak throughput rises from ~62 to ~74 questions per minute, still limited by the KV cache at 16 in flight. The README reports it as a fourth step rather than replacing the "+ MTP" numbers, so that each step is one measured change. One difference in setup: this run sent requests to the API in its container, the earlier ones to the API run locally; the unchanged generation rate and the drop in LLM calls account for the difference.
