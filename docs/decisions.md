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
