# EU AI Act compliance assistant: an agentic RAG prototype

A chatbot that answers practical questions about the **EU Artificial Intelligence Act**: *"We are building a CV-screening tool and launch in March 2027 — what applies to us, by when, and what is the maximum fine?"* It is built with **LangGraph**, runs a **local open-source LLM** (Qwen3.5-9B on vLLM), retrieves from the **consolidated text of the Act as amended in 2026**, and answers with citations to the articles it relies on.

| | |
|---|---|
| Retrieval: expected provision in the top 5 (42 search queries) | **0.95** |
| Answered fully correctly, dev / held-out test (15 questions each, 3 runs) | **80% / 82%** (automatic check); 82% / 91% after a hand audit of the failures |
| Median latency, one user | **4.0 s** (from 14.2 s in the initial design); first words of the answer after ~1–2 s (streamed) |
| Peak throughput on one RTX 4090 | **~74 questions per minute** |

Contents: [Problem](#1-problem-and-goal) · [Architecture](#2-architecture) · [Design decisions](#3-design-decisions) · [Evaluation](#4-evaluation) · [Load test](#5-load-test-and-bottleneck-analysis) · [Running it](#6-installation-and-running) · [Limitations](#7-limitations) · [Repository](#8-repository-layout)

The reasoning behind every change, including what did not work, is logged in [docs/decisions.md](docs/decisions.md).

---

## 1. Problem and goal

**Why this problem.** The AI Act applies in stages, carries fines of up to EUR 35 million or 7% of worldwide turnover, and was amended in July 2026 by Regulation (EU) 2026/1744 (the "Digital Omnibus"), which moved the main high-risk deadlines to December 2027 and August 2028, added new prohibitions and softened other duties. Summaries written before the amendment, and language models trained on them, now give wrong dates.

**Who it serves.** Compliance officers, product managers and consultants who are not AI Act specialists and need a first, checkable answer about *their* system: does the Act apply, which risk category, what must we do, by when, and what is the exposure. The answer for one system is spread over definitions (Article 3), prohibitions (Article 5), classification rules and annexes (Article 6, Annexes I and III), obligations (Articles 16, 26, 50, …), penalties (Article 99) and application dates (Article 113).

**Why agentic RAG.** One question typically needs several retrievals, a risk classification, a date lookup and a fine calculation — and which of these it needs depends on the question. A fixed retrieve-then-generate pipeline cannot decompose the question, cannot compute fines or compare dates reliably, and cannot notice missing evidence. What this looked like in development: the answering model computed a launch date in March 2027 as falling *after* 2 December 2027, and invented a fine of EUR 1.4 million for an SME whose cap is EUR 600,000; a single search for a multi-part question returns the obligations but not the dates or the fine rules. Here, routing decides how much work a question gets (an out-of-scope question takes ~1 s, a definition one search, a multi-part question a plan of four or five steps), deterministic tools supply dates, fines and classification rules with their source text, and code checks reject answers that cite provisions not among the sources.

**Scope.** The AI Act only (consolidated text of 27 July 2026, English). Not GDPR or national law; not legal advice.

## 2. Architecture

```mermaid
flowchart LR
    user([User]) --> ui["UI<br/>Streamlit"]
    ui -- HTTP --> api["API<br/>FastAPI + LangGraph agent"]
    api -- "OpenAI-compatible API" --> vllm["vLLM<br/>Qwen3.5-9B, FP8 weights, MTP<br/>(GPU)"]
    api -- SQL --> pg[("Postgres + pgvector<br/>vectors, full text, metadata")]
    ingest["aiact ingest<br/>(one-off)"] --> pg
```

### The agent graph (5 nodes)

```mermaid
flowchart TD
    start([question]) --> analyze
    analyze -- "out of scope" --> done([answer])
    analyze -- "simple: one search" --> execute
    analyze -- complex --> plan
    plan --> execute
    execute -- "more steps" --> execute
    execute -- "plan done" --> synthesize
    synthesize --> verify
    verify -- "ok, or retry used" --> done
    verify -- "missing information" --> execute
    verify -- "rewrite" --> synthesize
    execute -. "rag_search" .-> rag[["RAG subgraph"]]
    execute -. "classify_risk, get_deadline, calculate_fine" .-> tools[["Tools"]]
```

| Node | Does | Decision it makes |
|---|---|---|
| `analyze` | Triage: intent, language, user profile (role, turnover, SME, planned launch date) | Out of scope → fixed reply; simple → one search; complex → planner |
| `plan` | Breaks the question into tool steps; code then enforces rules the LLM does not follow reliably | Which tools, in which order |
| `execute` | Runs one step per pass; values that follow from other results are set by code | Loop until the plan is done |
| `synthesize` | Writes the answer from numbered sources and tool results | — |
| `verify` | Code checks: citations exist, every named provision is among the sources, every amount is grounded | Accept, or one retry (search more / rewrite) |

**State** (`src/aiact/agent/state.py`) holds the question, profile, plan, tool results, collected evidence, draft answer, verdict and a timed trace; evidence and results accumulate through reducers, one passage per article.

### Tools

| Tool | Kind | What it does |
|---|---|---|
| `rag_search` | the RAG subgraph | Searches the Act; returns graded evidence passages |
| `classify_risk` | LLM + rules | The LLM fills a factual checklist against the text of Article 5, Article 6, Annex III and Article 50; code applies the legal decision order |
| `get_deadline` | code | Application dates as amended (Article 113, transitions in Article 111); compares a planned launch date |
| `calculate_fine` | code | Article 99 caps: "whichever is higher" for undertakings, "lower" for SMEs (99(6)) and SMCs (99(6a)) |

Every table value in the code tools quotes the sentence of the Act it comes from, and a unit test checks each quote against the corpus. Tools return the text of their source provisions as evidence.

### The RAG subgraph

```mermaid
flowchart LR
    q([query]) --> prepare_query --> retrieve --> grade
    grade -- "weak results: rewrite the query" --> prepare_query
    grade -- "sufficient, or out of attempts" --> expand --> e([evidence])
```

Its own state; input a query, output evidence. `prepare_query` uses the query as given, and on a retry asks the LLM to rewrite it in the Act's vocabulary. `grade` (LLM) keeps the relevant results and decides whether they suffice. `expand` turns each matched chunk into its surrounding article ("search small, read big"), with the matched part marked.

**Hybrid retrieval** (`retrieve`), for each query:

1. **Exact lookup:** provisions named in the query ("Article 6(3)", "Annex III") are fetched directly.
2. **BM25:** the top 20 chunks by word overlap, weighted by how rare each word is (Postgres provides the stemmed words; the scoring runs in Python).
3. **Dense:** the top 20 chunks by embedding similarity (bge-m3, cosine).
4. **Reciprocal rank fusion:** each chunk scores 1/(60 + rank) for every list it appears in, summed. A chunk that both methods rank well beats one that only one method ranks first; ranks are used because BM25 scores and cosine similarities are not on a common scale.
5. Exact matches first, then the fused ranking; **one chunk per article**; the top 5 are kept.

### Corpus and indexing

- **Source:** consolidated AI Act, CELEX `02024R1689-20260727`, downloaded from the EU Publications Office by `aiact download`, pinned and verified by a text checksum; a snapshot is committed (`data/raw/`).
- **Parsing:** articles, paragraphs, annex points and sections from the XHTML structure; 635 provisions, 103 flagged as changed by the 2026 amendment.
- **Chunking:** along the Act's structure, not fixed windows: one chunk per paragraph or annex point; long provisions (e.g. the 68 definitions of Article 3) split at their list items. 738 chunks, median 109 tokens.
- **Index:** Postgres with pgvector (dense), a full-text column (BM25 is computed over its lexemes) and ordinary columns for exact lookup. Each chunk is also indexed with three LLM-generated everyday-language questions it answers ("doc2query"), which closed most of the gap between user and legal vocabulary.

## 3. Design decisions

| Decision | Why | Alternatives considered |
|---|---|---|
| **Qwen3.5-9B, FP8 weights, on vLLM** | The newest model that fits a 24 GB GPU with room for the KV cache; Apache-2.0; tool use and structured output; multilingual. vLLM quantizes the weights to FP8 at load time (the RTX 4090 supports FP8 natively): ~10 GB instead of ~19 GB. The KV cache stays 16-bit | 27B+ models do not fit; a 4B model is weaker at planning |
| **Thinking mode off** | Same quality on the check questions, 12× slower | On for classification only: 70+ s per call |
| **Structured output with guided decoding** | Every plan, triage and checklist is valid JSON by construction | Parse-and-retry |
| **Planner + executor, not a free tool-calling loop** | Predictable, testable, and decomposition is visible in the state | ReAct-style loop |
| **Rules in code where the LLM was unreliable** | The planner chose the wrong fine tier and deadline category; the answering model compared dates wrongly. Code now binds those values and compares dates | Prompt tuning only |
| **Postgres + pgvector** | One store for vectors, full text and metadata; small corpus; available as a managed service (e.g. Azure) | Qdrant, OpenSearch |
| **Hybrid retrieval with BM25 in Python** | Postgres `ts_rank` ignores term rarity, which made hybrid search *worse* than dense alone; BM25 fixed it | Dense only, `ts_rank` |
| **Reranker off** | +0.02 recall for ~7 s per search on CPU | Reranker on GPU (a candidate optimization) |
| **LLM self-review off; code checks on** | Over 3 runs the LLM review rejected nearly every answer, did not improve quality, and added 53% latency | Keep it |
| **Speculative decoding with the model's MTP layer** | 1.6× faster generation; −27 to −38% latency | See the optimization table below |

## 4. Evaluation

Two question sets were written **before** the retrieval and agent code, from the text of the Act: a **development set** (15 questions, used while improving the system) and a **held-out test set** (15 questions, run only at milestones). They cover definitions, scope, classification, prohibited practices, roles, transparency, dates, fines, the 2026 amendment, multi-part, out-of-scope and vague questions. Each question lists the expected intent, risk category, provisions, key facts (dates, amounts) and known-wrong values (e.g. pre-amendment dates). Expected answers were checked against the legal text by the author, not by a lawyer — in a real project an expert would review them. Details: [eval/README.md](eval/README.md).

### Retrieval

`aiact eval retrieval` scores search alone, on fixed queries: a separate set of **42 hand-written search queries**, and the development questions (as asked, and the planner's queries for them, from a frozen snapshot).

![Retrieval recall by method](docs/figures/retrieval.png)

Recall@5 (expected provisions among the top 5, article level):

| Method | 42 search queries | Dev questions as asked | Dev, planner's queries | **Test** questions as asked | **Test**, planner's queries | Latency |
|---|---|---|---|---|---|---|
| Keyword (Postgres ts_rank) | 0.86 | 0.78 | 0.58 | 0.73 | 0.45 | 13 ms |
| Keyword (BM25) | 0.93 | 0.68 | 0.68 | 0.73 | 0.59 | 2 ms |
| Dense (bge-m3) | 0.93 | 0.78 | 0.72 | 0.95 | 0.45 | 47 ms |
| Hybrid | 0.90 | 0.78 | 0.72 | 0.82 | 0.59 | 46 ms |
| **Hybrid, one chunk per article** (used) | **0.95** | **0.78** | **0.75** | **0.82** | **0.59** | 45 ms |
| RAG subgraph (+ LLM grading) | 0.93 | 0.78 | 0.75 | 0.86 | 0.41 | 510 ms |

The 42 search queries were also used to choose between retrieval variants (BM25 vs `ts_rank`, generated questions, one chunk per article), so they act as a retrieval development set; the 11 held-out test questions with retrieval labels are the independent check. On them the chosen method holds up with the questions as asked (0.82), but dense search alone does better (0.95), and the planner's queries do worse (0.59; dev 0.75). With 11 queries one query is 0.09, so these differences are within noise, but they do not confirm hybrid over dense; a larger labelled set would be needed to decide. The planner's misses are mostly provisions it leaves to the classification tool (Annex III, Article 6), which the agent then collects anyway: evidence recall end to end is 0.92 on the test set. They are kept apart from the development questions because they measure different things: one expected provision per search query, the input the retriever actually gets from the agent, versus full user questions labelled for the final answer.

The LLM grading in the subgraph keeps recall about the same and cuts the evidence passed to the answering model from 5 passages to about 2.

### End-to-end

`aiact eval agent --repeat 3` runs the whole agent on each question and scores every stage from the final state, with checks in code (no LLM judge):

| Metric | Stage | Check |
|---|---|---|
| Triage | `analyze` | the intent is one of the expected ones |
| Risk category | `classify_risk` | exact match with the label |
| Evidence recall | search and tools | expected provisions are among the collected sources |
| Citation recall | answer | expected provisions are cited |
| Key facts | answer | required dates, amounts and terms appear; amounts and dates are normalised ("€60 million" = "EUR 60,000,000"), terms may list alternatives |
| Known-wrong values | answer | e.g. the pre-amendment date or the wrong fine tier does not appear |
| **Answered fully correctly** | whole system | all key facts, no known-wrong value, right risk category |

"Today" is fixed at 4 December 2026 for date questions; `scripts/reproduce_quality.sh` reruns all of this section ([how](#reproducing-the-results)). vLLM is not deterministic under concurrent batching even at temperature 0 (two runs of identical code differed by three questions), so each set is run 3 times and reported as mean and range.

![End-to-end quality, dev and test](docs/figures/quality.png)

| Metric, mean (min–max) of 3 runs | Dev set | Test set (held out) |
|---|---|---|
| Answered fully correctly | 12.0 (11–13) of 15 | 12.3 (11–13) of 15 |
| Triage | 1.00 | 1.00 |
| Risk category | 0.94 (0.83–1.00) | 0.80 |
| Evidence recall | 0.96 (0.95–0.97) | 0.92 |
| Citation recall | 0.96 (0.93–1.00) | 1.00 |
| Key facts found | 0.88 (0.84–0.92) | 0.88 (0.81–0.94) |
| Median latency (4 questions in parallel) | 8.9 s | 9.1 s |

The held-out test set scores as well as the development set: the prompts were not fitted to the development questions. Results: [dev](docs/results/final/agent_dev_x3.md), [test](docs/results/final/agent_test_x3.md).

**Hand audit of the failures.** Matching strings is precise about what an answer must contain, but it cannot tell a paraphrase or a correct contrast from an error. Every failing answer (17 of 90) was therefore read against the reference answer and the Act ([audit](docs/results/final/audit.md)):

| Failing answers | Dev | Test |
|---|---|---|
| Real errors | 7 | 3 |
| Correct, but an expected date the question did not ask for is missing | 1 | 1 |
| Correct; the check was wrong (paraphrase, or a known-wrong value named as a contrast) | 1 | 4 |
| **Correct after the audit** | **37 of 45 (82%)** | **41 of 45 (91%)** |

**What goes wrong.** Of the 10 real errors, 5 are in the answer although the evidence was complete, 4 in risk classification and 1 in retrieval:
- *Roles* (dev-04, all runs): for a chatbot bought from a vendor, the answer puts the provider's transparency duty on the deployer.
- *Fine tiers* (dev-08, 2 of 3 runs): for an SME, the answer once applies the prohibited-practices tier and once contradicts itself, although the fine tool returned the right amount. The answering model mixes up the tiers it is shown.
- *Exceptions* (test-11, all runs): a tool that only reformats CVs is rightly "not high-risk", but the classifier misses the Article 6(3) "narrow procedural task" exception and adds transparency duties that do not apply. Recognising *that* something is (not) high-risk is more reliable than *why*.
- *Role change* (dev-15, 1 run): Article 25 (a deployer who changes a system's purpose becomes its provider) was not retrieved, so the answer says "deployer".

**Limits of this evaluation.**
- Only failing answers were audited. A passing answer can still be wrong in a way the checks cannot see (a negation, a wrong statement next to the right figure).
- 15 questions per set and one annotator, who also wrote the prompts; differences of one question are within run-to-run noise.
- No faithfulness score: whether every claim follows from the sources needs a judge. The only free judge here is the same 9B model, and as the LLM self-review in `verify` it flagged unsupported claims in nearly every answer, mostly wrongly (see [design decisions](#3-design-decisions)). Next steps would be an independent, stronger judge for answer correctness against the reference answers and for faithfulness, calibrated against this hand audit, and an isolated test of the answering step with the right provisions given.

## 5. Load test and bottleneck analysis

`aiact loadtest` sends questions from all three sets (220 per configuration, fixed order) to the HTTP API with 1, 4 and 8 questions in flight, records the agent's per-step timings, and samples vLLM's metrics (requests running and waiting, KV-cache use, tokens per second). Hardware: one RTX 4090 (24 GB) for vLLM; embedder on CPU. `scripts/reproduce_performance.sh` reruns the final configuration ([how](#reproducing-the-results)). Re-measuring the earlier ones needs the code or settings of their time: the check fix reverted (third), the LLM review switched back on (`VERIFY_LLM=true` for the API, second) and MTP removed from `compose.yml` (first).

![Latency per configuration](docs/figures/latency.png)

| Questions in flight | p50: initial → verifier removed → + MTP → + check fix | p95: initial → verifier removed → + MTP → + check fix |
|---|---|---|
| 1 | 14.2 → 7.4 → 5.0 → **4.0 s** | 27.1 → 17.2 → 10.6 → **9.7 s** |
| 4 | 15.7 → 9.5 → 6.9 → **5.4 s** | 28.3 → 17.4 → 13.3 → **11.3 s** |
| 8 | 21.7 → 13.0 → 9.1 → **6.9 s** | 37.3 → 21.7 → 17.1 → **15.5 s** |

Median latency by route (final configuration, 4 in flight): out of scope 0.9 s, simple 5.0 s, complex 9.4 s. The answer is streamed to the UI token by token, so its first words appear after triage, search and the first token, ~1–2 s on a simple question, while the rest is still being written.

### The bottleneck: generating text

![Where the time goes](docs/figures/time_breakdown.png)

Writing the answer takes the largest share of every question's time (about two thirds initially, over half now); the other LLM calls (triage, planning, classification, grading) most of the rest. Retrieval (~0.2 s) and the code tools (milliseconds) are negligible. One request generates ~62 tokens per second, so the answer alone takes seconds. The three optimizations follow from this, each measured on its own:

1. **LLM self-review removed.** It rejected nearly every answer, so most answers were written twice, without a measurable quality gain (3 runs each). Halved latency.
2. **Speculative decoding with Qwen3.5's built-in multi-token-prediction (MTP) layer.** The layer drafts two tokens; the model verifies them in one pass (2.4 tokens per step on average, 70% of drafts accepted): 68 → ~110 tokens per second. It also speeds up the short JSON outputs of triage, planning and classification (−40 to −55%). Outputs are not bit-identical (batched verification changes near-ties in wording); answer quality stayed within the run-to-run range. Cost: 26% of the KV cache.
3. **Fewer false alarms in the code checks.** The check that every provision named in an answer is among its sources rejected correct answers that cited, say, Article 6(2) from Annex III, whose own text names Article 6(2). Each false alarm meant writing the answer again. Provisions named inside a source now count as grounded: LLM calls per question fell from 5.7 to 4.9, and the time spent writing answers by a quarter (4.8 → 3.6 s at 4 in flight). A quality fix that also paid off in speed.

The baseline run also exposed a crash under load — an answer check parsed an amount across a line break — which was fixed before the comparison runs.

### Capacity

![Throughput by concurrency](docs/figures/throughput.png)

| Questions in flight | 1 | 4 | 8 | 16 | 32 |
|---|---|---|---|---|---|
| Throughput (per minute) | 11.6 | 38.0 | 56.9 | **74.3** | 69.5 |
| p50 latency | 4.0 s | 5.4 s | 6.9 s | 10.4 s | 21.2 s |
| KV cache used (max) | 11% | 35% | 67% | 100% | 100% |

vLLM batches concurrent requests, so throughput grows with concurrency until **~74 questions per minute at about 16 in flight**. There the KV cache is full: vLLM keeps ~13 requests running, queues the rest, and latency grows with no gain in throughput. MTP's cache cost is the trade-off: free speed at low load, the binding constraint at peak.

### Further optimizations (not implemented)

| Option | Expected effect | Trade-off |
|---|---|---|
| FP8 KV cache (`--kv-cache-dtype fp8`) | ~2× cache: higher peak throughput | Small quality risk, to be measured |
| Larger GPU-memory share for vLLM (0.70 now) | More cache | The GPU also drives the desktop on this machine |
| Run independent plan steps in parallel (LangGraph `Send`) | ~1–2 s on complex questions | Dependent steps still wait for the classification |
| Shorter answers | Generation time is proportional to length | Less complete answers |
| Fewer LLM calls (merge triage and planning; no grading) | ~0.5–1.5 s | Quality risk; grading shortens prompts |
| Reranker on GPU | Better ranking for raw questions | GPU memory |
| More GPUs or replicas | Throughput | Cost |

## 6. Installation and running

Requirements: Linux, an NVIDIA GPU with ≥ 20 GB free memory (vLLM takes 70% of a 24 GB card), Docker with Compose and the [NVIDIA container toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).

### With Docker (everything)

```bash
git clone https://github.com/csabazsolnai/pwc_task.git && cd pwc_task
docker compose up -d --build
```

Then open **http://localhost:8501**. The first start takes a while: vLLM downloads the model (~19 GB, into `~/.cache/huggingface` on the host) and the one-off `ingest` job downloads the embedding model and indexes the Act (~4 minutes on CPU). Later starts take about a minute, and `ingest` skips indexing when the corpus, chunking and generated questions are unchanged. `docker compose ps` shows the progress; the UI starts once the API is healthy.

| Service | What it is | Port |
|---|---|---|
| `vllm` | Qwen3.5-9B behind an OpenAI-compatible API (GPU) | 8000 |
| `postgres` | pgvector: vectors, full text, metadata | 5433 |
| `ingest` | one-off: parse, chunk, embed and index the corpus | – |
| `api` | FastAPI + the LangGraph agent: `POST /ask`, `POST /ask/stream`, `GET /health` | 8080 |
| `ui` | Streamlit | 8501 |

`ingest`, `api` and `ui` share one image ([Dockerfile](Dockerfile): Python 3.12, CPU build of torch, non-root user). The corpus snapshot and the generated search questions are part of the repository, so indexing needs neither the network for the text nor the LLM; an index built in a fresh container is identical to the one the results were measured on (same fingerprint and vectors).

### Reproducing the results

Two scripts rerun everything behind the numbers in this README, with Docker only, and print the reproduced numbers next to the committed ones:

```bash
scripts/reproduce_quality.sh        # retrieval and end-to-end evaluation, dev and test (~6 min)
scripts/reproduce_performance.sh    # load test at 1, 4, 8, 16 and 32 in flight (~10 min)
```

Times are on one RTX 4090, after the first start. The scripts start the system if needed, write to `results/quality/` and `results/performance/` (the committed results in `docs/results/` are not touched; each folder has a `run.log`), and end with a comparison. From a run of `reproduce_quality.sh`:

```
End to end, test set: mean (min–max) over runs

                                                 committed              reproduced
  Answered fully correctly (of 15)     12.33 (11.00–13.00)     12.33 (12.00–13.00)
  Triage                                  1.00 (1.00–1.00)        1.00 (1.00–1.00)
  Risk category                           0.80 (0.80–0.80)        0.85 (0.75–1.00)
  Evidence recall                         0.92 (0.92–0.92)        0.95 (0.92–1.00)
  Citation recall                         1.00 (1.00–1.00)        1.00 (1.00–1.00)
  Key facts found                         0.88 (0.81–0.94)        0.88 (0.88–0.88)
```

What to expect: retrieval numbers are identical (the index is reproducible, see above). End-to-end numbers vary from run to run, because vLLM is not fully deterministic under concurrent batching; they should fall within or near the committed range. Load-test latency depends on the GPU and on what else runs on it; the committed numbers are from one RTX 4090 used only for this. Options: `RUNS=1` for one end-to-end run per set; `LEVELS=1:20,4:100 HIGH_LEVELS=` for a shorter load test. The hand audit of failing answers is not automated: [docs/results/final/audit.md](docs/results/final/audit.md) shows how the committed failures were judged.

Single evaluations run in the same image, e.g. `docker compose run --rm api aiact eval agent --set test`.

### Locally (for development)

Python 3.12 and Poetry; vLLM and Postgres still run in Docker.

```bash
python3 -m venv venv && source venv/bin/activate
pip install poetry && poetry install          # torch is the CPU build

docker compose up -d vllm postgres
aiact download                                # pinned corpus (also committed)
aiact ingest                                  # parse, chunk, embed, index

aiact ask "Is a CV screening tool high-risk?" # one question, with its trace
uvicorn aiact.api.main:app --port 8080        # the API
streamlit run src/aiact/ui/app.py             # the UI, at http://localhost:8501
```

Evaluations, load test and tests:

```bash
aiact eval retrieval --set retrieval          # retriever, 42 search queries
aiact eval agent --set dev --repeat 3         # end to end, 3 runs
aiact loadtest --levels 1:20,4:100,8:100      # needs the API running
python scripts/make_figures.py                # README figures from docs/results
pytest                                        # 85 tests (incl. UI and API), no GPU or database needed
```

If Hugging Face downloads stall, set `HF_HUB_DISABLE_XET=1`.

## 7. Limitations

- **One annotator.** Expected answers were checked by the author against the legal text, not by a lawyer; the held-out set was written by the same person who tuned the prompts.
- **Small evaluation sets** (15 + 15 questions, 42 retrieval queries): differences of one or two questions are within run-to-run noise.
- **Classification is the weakest component**: the 9B model recognises *that* a practice is prohibited more reliably than *which* point applies, and near-tie cases flip between runs.
- **English only** so far; the corpus is available in Hungarian and bge-m3 is multilingual.
- **The consolidated text has no legal effect**; only the texts published in the Official Journal are authentic. Answers are not legal advice.

## 8. Repository layout

```
src/aiact/
  corpus/    download, parse, chunk the Act
  index/     embeddings, Postgres store, BM25, generated questions
  rag/       retrieval functions, evidence passages, RAG subgraph
  tools/     classify_risk, get_deadline, calculate_fine
  agent/     state, prompts, schemas, code checks, main graph
  api/       FastAPI app (answers, and streamed steps and tokens)
  ui/        Streamlit app
  eval/      retrieval and end-to-end evaluations
  loadtest/  load test
eval/        question sets (dev, test, retrieval) and frozen planner queries
scripts/     reproduce the results, build the figures
docs/        design, decisions log, results, figures
tests/       unit tests
```
