# Design: EU AI Act Compliance Assistant (Agentic RAG)

Status: agreed, 2026-12-04, before the build. This is the plan as written then; the [README](../README.md) describes the system as built, and every change made during the build is logged, with its reason, in [decisions.md](decisions.md).

## 1. Problem and goal

**User:** a compliance officer, product manager or consultant who is not an AI Act specialist.

**Need:** "We use, or plan to build, an AI system. Does the AI Act apply, what must we do, by when, and what is the exposure if we don't?" The answer for one system is spread across definitions, Article 5 (prohibited practices), Article 6 and Annex III (high-risk), the obligations chapters, Article 50 (transparency), Article 99 (penalties) and Article 113 (application dates). The 2026 amendment (Regulation (EU) 2026/1744) moved key dates, so older summaries and the original text give wrong answers.

**Goal:** a first, cited, honest answer in under a minute that a person can check against the law. Not legal advice.

**Why agentic RAG:** one question typically needs several retrievals, a classification, a date lookup and a calculation, and which of these it needs depends on the question. Fixed retrieve-then-generate cannot decompose, cannot compute fines or dates reliably, and cannot notice missing evidence.

**Out of scope:** GDPR and other EU law, national implementation, case law, legal advice.

## 2. Corpus

| Source | ID | Use |
|---|---|---|
| Consolidated AI Act, 27 July 2026 (English) | CELEX `02024R1689-20260727` | Main index (MVP) |
| Same, Hungarian | same ID, `Accept-Language: hun` | Iteration 2 |
| Recitals of 2024/1689 and 2026/1744 | `32024R1689`, `32026R1744` | Optional, labelled non-binding |

- ~61k words: 119 articles, 14 annexes. Fetched as XHTML from `publications.europa.eu/resource/celex/<id>` (eur-lex.europa.eu blocks scripts).
- Structure is in element IDs (`art_6`, `art_4a`, `anx_III`), so we chunk by legal structure, not by PDF layout.
- Amendment markers (`▼M1`) let us tag chunks as amended by 2026/1744. The UI shows this.
- Consolidated texts have no legal effect; README and UI say so.

## 3. Architecture

```
            ┌──────────── docker compose ─────────────┐
 browser ──►│ ui (Streamlit) ──HTTP/stream──► api (FastAPI + LangGraph)
            │                                   │   │
            │                         vllm (OpenAI API, GPU)
            │                                   │
            │                         postgres + pgvector
            │  ingest (one-shot): download → parse → chunk → embed → index
            └─────────────────────────────────────────┘
```

- **One Docker image** for `ingest`, `api` and `ui` (different commands); vLLM and Postgres use pinned upstream images.
- **API separate from UI:** the load test hits the same endpoint the UI uses, and vLLM batching shows up under concurrency. The API streams graph events (node started/finished, routing decision, plan, evidence) as NDJSON; Streamlit renders them live.
- **Mock LLM mode** (`LLM_BACKEND=mock`): deterministic, schema-valid outputs, no GPU. Used for unit tests and for graders without an NVIDIA GPU.

### Component choices

| Component | Choice | Reason | Alternative |
|---|---|---|---|
| LLM | Qwen3-8B (FP8) on vLLM, thinking off | Tool calling and JSON output, multilingual incl. Hungarian, fits 24 GB with room for KV cache | Qwen3-14B AWQ if quality needs it; confirm newest suitable release at M0 |
| Structured output | vLLM guided decoding (JSON schema) | Plans and classifications always parse | Retry-on-parse-error |
| Embeddings | BAAI/bge-m3 | Multilingual (EN/HU), strong on long text | multilingual-e5 |
| Reranker | BAAI/bge-reranker-v2-m3 | Multilingual cross-encoder | none (ablation) |
| Store | Postgres + pgvector + full-text search | One store for vectors, keyword search, exact article lookup by metadata, and later checkpoints and logs; matches "relational and vector DBs" in the job ad | Qdrant |
| Framework | LangGraph 1.x, langchain-openai client pointed at vLLM | Required | — |

Embedder and reranker run in the api process, on CPU in the MVP (small image, simple). Device is configurable; the load test tells us whether to move them to GPU.

## 4. Main graph (5 nodes)

```
START → analyze ──out_of_scope──────────────────────────────► END
           │ simple ──────────────┐
           │ complex              ▼
           └──► plan ──► execute ⟲ (more steps) ──► synthesize ──► verify ──ok──► END
                  ▲                                                   │
                  └──────────── missing evidence (max 1 retry) ───────┘
```

| Node | LLM? | Reads | Writes | Decision it makes |
|---|---|---|---|---|
| `analyze` | yes | question, history | intent, profile, language; refusal text if out of scope | route: out_of_scope / simple / complex |
| `plan` | yes | question, profile, tool specs, verifier feedback | plan (list of steps) | which tools, in which order |
| `execute` | no (tools may) | plan, step index, profile, results | evidence, tool results, step index | loop or move on |
| `synthesize` | yes | question, evidence, tool results | draft with citations | — |
| `verify` | yes + rules | draft, evidence | verdict, missing items, retries | accept or re-plan |

- **Simple path:** `analyze` emits a one-step plan (`rag_search`), skipping `plan`. Saves an LLM call on definition-style questions; this is also a load-test talking point.
- **Verify** has a rule part (every cited article must appear in the evidence; numbers in the draft must come from tool results) and an LLM part (unsupported claims). One retry at most.
- **Argument binding:** plan steps can refer to earlier results (e.g. `get_deadline(category=from_classification)`). When a plan contains `classify_risk`, `execute` derives the deadline category and fine tier from its result in code and overrides the planner's values (the M0 check showed the planner choosing the wrong fine tier; see `docs/decisions.md`, entry 3).

### State

```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]   # chat history
    question: str
    language: Literal["en", "hu"]
    intent: Literal["out_of_scope", "simple", "complex"]
    profile: Profile            # role, system description, turnover, SME, sector
    plan: list[Step]            # {tool, args, purpose}
    step: int
    results: Annotated[list[ToolResult], operator.add]
    evidence: Annotated[list[Passage], merge_dedupe]
    draft: str
    verdict: Verdict            # ok | missing, with missing items
    retries: int
    timings: Annotated[dict, merge]            # per-node latency, for the load test
```

## 5. RAG subgraph

Own state (query, attempts, candidates); returns only `evidence`. Called by the `rag_search` tool from `execute`.

```
prepare_query → retrieve → rerank → grade ──ok──► END (evidence)
      ▲                                │
      └────── weak (max 2 attempts) ───┘
```

- **prepare_query:** extract explicit references ("Article 6(3)", "Annex III") for exact lookup; on retry, the LLM rewrites the query.
- **retrieve:** hybrid of exact lookup, dense (pgvector) and keyword (Postgres full-text), fused with reciprocal rank fusion; top ~20.
- **rerank:** cross-encoder, keep top ~5.
- **grade:** reranker score threshold in the MVP (no LLM call); LLM grading is an ablation.

## 6. Tools

| Tool | Kind | Behaviour |
|---|---|---|
| `rag_search(query)` | retrieval | the subgraph |
| `classify_risk(description, role)` | LLM + rules | LLM fills a fixed checklist (Art. 5 practices, Annex III areas, Annex I product, Art. 6(3) exceptions, Art. 50 triggers) with the relevant legal text in the prompt; code derives the category. Can return `insufficient_information`. |
| `calculate_fine(violation, turnover, sme)` | code | Art. 99 caps: fixed amount vs % of worldwide turnover, higher of the two, lower for SMEs. Without turnover, returns the formula. |
| `get_deadline(category or obligation, today)` | code | Table from Art. 113 as amended: date, days left, source article. |

Tools fetch the text of the provisions they rely on by reference (not by search) and return it with their result, so the answer can quote the law behind every figure and the verifier can check it. `classify_risk` puts the text of Article 5, Article 6 and Annex III into its prompt the same way. Every value in the fine and deadline tables cites its article, and a unit test checks that the cited text in the corpus contains that value. **All figures must be verified against the consolidated text** (the amendment added SME/small mid-cap changes that may affect fines).

## 7. Ingestion and reproducibility

- `aiact download`: pinned CELEX IDs → `data/raw/`; checksum of extracted text and article/annex counts verified. A compressed snapshot is committed as fallback (reuse notice to check).
- `aiact ingest`: parse → chunk → embed → upsert. Chunks follow the act's structure (paragraph, annex point or section; long provisions split at their list items into ~150-token pieces) with a heading such as "Article 5(1), points (c)–(e) — Prohibited AI practices". At answer time the surrounding article is read ("search small, read big"); see `docs/decisions.md`, entry 4. Idempotent; metadata: article, paragraph, title, chapter, amended, language.
- Pinned: `poetry.lock`, image tags, model revisions. Temperature 0, fixed seeds.
- `docker compose up` runs ingest once, then api and ui. Final check: fresh clone on a clean Docker state.

## 8. UI (Streamlit)

Chat on the left; on the right, live for each answer: node trace with routing decisions, the plan with step status, retrieved passages with scores, article links and an "amended" badge, tool outputs, verifier verdict, per-node timings. Disclaimer in the footer.

## 9. Evaluation

**Set:** 15 questions in `eval/questions.yaml`, covering definition, classification, role, transparency, deadlines, fines, the amendment, prohibited practice, multi-part, out of scope, and too vague. Each has expected intent, risk category (if any), articles that must be cited, and key facts (dates, amounts). Expected answers are checked against the legal text by a person.

| Metric | Level | How |
|---|---|---|
| Routing accuracy | `analyze` | exact match |
| Retrieval recall@5 | RAG subgraph | expected articles in evidence |
| Classification accuracy | `classify_risk` | exact match |
| Key-fact accuracy | full workflow | deterministic match of dates and amounts |
| Citation precision/recall | full workflow | cited vs expected articles |
| Faithfulness (optional) | full workflow | LLM judge, same local model; bias noted |

**Later improvement (after the MVP):** an LLM judge scoring completeness against the reference answer and faithfulness to the retrieved evidence, for every question, as a secondary column. The only local judge is the model under test, so it would be validated first against the author's own scores on a sample of answers.

**Comparisons:** naive RAG baseline (retrieve + generate) vs full agent; with vs without verifier; with vs without reranker. These give the "why agentic" argument numbers.

## 10. Load test

- 100 queries (eval questions plus paraphrases) against the API at concurrency 1, 4 and 16; async Python script, results to CSV and a Markdown table.
- Metrics: p50/p95/p99 end-to-end latency, throughput, per-node latency, LLM calls and tokens per query, vLLM queue time and KV-cache use (vLLM `/metrics`).
- Expected bottleneck: sequential LLM calls (decode time) per question; possibly CPU reranking under concurrency. To be confirmed by data.
- Candidate optimizations: run independent plan steps in parallel (LangGraph `Send`); vLLM prefix caching for shared prompts; skip `verify` for simple questions; reranker on GPU; smaller model for `analyze`.

## 11. Plan

| Milestone | When | Done when |
|---|---|---|
| M0 Skeleton and model check | Fri evening | compose starts vLLM and Postgres; model returns valid plan JSON for 5 sample questions → go/no-go on model |
| M1 Corpus and RAG | Sat morning | ingest works; RAG subgraph recall@5 measured |
| M2 MVP | Sat afternoon | all 5 nodes, 4 tools, API, UI working end to end |
| M3 Eval and load test | Sun morning | first numbers |
| M4 Improve and document | Sun afternoon | fix weakest metric, README, fresh-clone test |
| Stretch | if time | Hungarian, ablations, MLflow tracing, clarify via `interrupt`, parallel steps |

### Repository layout

```
pyproject.toml  poetry.lock  Dockerfile  compose.yml  README.md
src/aiact/
  config.py  llm.py (vLLM client + mock)  cli.py
  corpus/   download.py  parse.py  chunk.py
  index/    store.py  embed.py
  rag/      graph.py
  agent/    state.py  nodes.py  graph.py  prompts.py
  tools/    rag_search.py  risk.py  fines.py  deadlines.py
  api/      main.py
  ui/       app.py
eval/       questions.yaml  run_eval.py  results/
loadtest/   run.py  results/
tests/
data/raw/   pinned snapshot
```

### Risks

| Risk | Mitigation |
|---|---|
| 8B model unreliable at planning or checklists | guided JSON decoding; M0 check; 14B fallback; simplify plan schema |
| Wrong legal figures in tables | article citations plus corpus-backed unit tests; manual check |
| Too many LLM calls → slow | simple path; measured in load test |
| Scope creep | stretch list only after M4 |

## 12. Decisions and open questions

**Decided (2026-12-04):**
- Commits carry a `Co-Authored-By: Claude` line.
- Separate FastAPI service from the MVP on.
- Package `aiact`, CLI `aiact`.
- MVP: standalone questions; follow-up rewriting later.
- Recitals not indexed in the MVP.
- Model: start with Qwen3-8B; change it if the M0 check or evaluation says so.
- Expected answers in the eval set are reviewed by the author, not a legal expert; stated as a limitation in the README.
- README in English only.
- A cleaned version of this document is committed as `docs/design.md`.
- The real model needs an NVIDIA GPU; mock mode is the fallback.
- The repository will be public.
- Problems found during the build, and how they were handled, are recorded in `docs/decisions.md` and summarised in the README.
- Vector store: Postgres + pgvector, chosen over Qdrant and OpenSearch because the corpus is small and one service covers vectors, keyword search and relational data.
- Retrieval: hybrid (exact article lookup + keyword + dense, merged with reciprocal rank fusion, then reranked). To be confirmed against keyword-only and dense-only at M1.
