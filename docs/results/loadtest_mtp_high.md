# Load test

Levels 16:100,32:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 16 | 100 | 0 | 14.1 s | 23.7 s | 26.3 s | 30.5 s | 32.5 s | 62.0/min | 5.4 | 12.9 / 16 | 5 | 100% | 607 |
| 32 | 100 | 0 | 26.5 s | 45.8 s | 50.5 s | 59.8 s | 71.7 s | 59.7/min | 5.8 | 13.0 / 20 | 20 | 100% | 610 |

## Where the time goes (mean per request, ms)

| Component | c=16 | c=32 |
|---|---|---|
| synthesize | 9,047 (61%) | 14,635 (51%) |
| analyze | 2,191 (15%) | 4,659 (16%) |
| search: grade | 1,317 (9%) | 5,161 (18%) |
| tool: classify_risk | 1,173 (8%) | 1,765 (6%) |
| plan | 866 (6%) | 1,715 (6%) |
| search: retrieval | 120 (1%) | 107 (0%) |
| search: rewrite | 72 (0%) | 600 (2%) |
| search: expand | 15 (0%) | 12 (0%) |
| tool: get_deadline | 2 (0%) | 2 (0%) |
| tool: calculate_fine | 1 (0%) | 1 (0%) |
| verify | 0 (0%) | 0 (0%) |

## Median latency by route

| Route | c=16 | c=32 |
|---|---|---|
| out_of_scope | 1.6 s (n=6) | 5.5 s (n=3) |
| simple | 11.7 s (n=66) | 24.5 s (n=66) |
| complex | 22.8 s (n=28) | 40.0 s (n=31) |
