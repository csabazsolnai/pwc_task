# Load test

Levels 1:20,4:100,8:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | 0 | 14.2 s | 24.7 s | 27.1 s | 28.6 s | 28.6 s | 4.1/min | 6.6 | 0.9 / 1 | 0 | 9% | 64 |
| 4 | 100 | 10 | 15.7 s | 24.9 s | 28.3 s | 30.9 s | 32.8 s | 14.1/min | 6.6 | 3.8 / 4 | 0 | 24% | 204 |
| 8 | 100 | 6 | 21.7 s | 34.7 s | 37.3 s | 44.2 s | 50.1 s | 20.4/min | 6.9 | 7.4 / 8 | 1 | 36% | 316 |

## Where the time goes (mean per request, ms)

| Component | c=1 | c=4 | c=8 |
|---|---|---|---|
| synthesize | 7,835 (53%) | 9,317 (58%) | 12,732 (57%) |
| verify | 3,146 (21%) | 2,826 (18%) | 4,235 (19%) |
| analyze | 1,192 (8%) | 1,405 (9%) | 1,854 (8%) |
| tool: classify_risk | 1,086 (7%) | 696 (4%) | 1,090 (5%) |
| search: grade | 621 (4%) | 848 (5%) | 1,191 (5%) |
| plan | 538 (4%) | 586 (4%) | 776 (3%) |
| search: retrieval | 174 (1%) | 218 (1%) | 244 (1%) |
| search: rewrite | 58 (0%) | 91 (1%) | 130 (1%) |
| search: expand | 27 (0%) | 30 (0%) | 32 (0%) |
| tool: calculate_fine | 2 (0%) | 1 (0%) | 1 (0%) |
| tool: get_deadline | 1 (0%) | 1 (0%) | 1 (0%) |

## Median latency by route

| Route | c=1 | c=4 | c=8 |
|---|---|---|---|
| out_of_scope | 1.2 s (n=1) | 1.3 s (n=5) | 2.1 s (n=5) |
| simple | 12.2 s (n=13) | 14.4 s (n=61) | 20.1 s (n=63) |
| complex | 24.0 s (n=6) | 22.5 s (n=24) | 30.4 s (n=26) |
