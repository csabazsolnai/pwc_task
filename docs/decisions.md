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
