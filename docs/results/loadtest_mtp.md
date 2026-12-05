# Load test

Levels 1:20,4:100,8:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | 0 | 5.0 s | 9.9 s | 10.6 s | 14.6 s | 14.6 s | 9.7/min | 5.6 | 0.9 / 1 | 0 | 14% | 102 |
| 4 | 100 | 0 | 6.9 s | 12.3 s | 13.3 s | 15.8 s | 16.7 s | 31.5/min | 5.7 | 3.6 / 4 | 3 | 39% | 321 |
| 8 | 100 | 0 | 9.1 s | 15.7 s | 17.1 s | 22.8 s | 23.0 s | 47.8/min | 5.7 | 7.1 / 8 | 1 | 63% | 526 |

## Where the time goes (mean per request, ms)

| Component | c=1 | c=4 | c=8 |
|---|---|---|---|
| synthesize | 3,953 (64%) | 4,760 (64%) | 6,052 (64%) |
| analyze | 750 (12%) | 1,009 (14%) | 1,214 (13%) |
| tool: classify_risk | 493 (8%) | 501 (7%) | 902 (9%) |
| search: grade | 383 (6%) | 527 (7%) | 593 (6%) |
| plan | 327 (5%) | 358 (5%) | 534 (6%) |
| search: retrieval | 189 (3%) | 178 (2%) | 166 (2%) |
| search: expand | 35 (1%) | 26 (0%) | 25 (0%) |
| search: rewrite | 32 (1%) | 56 (1%) | 36 (0%) |
| tool: get_deadline | 5 (0%) | 4 (0%) | 6 (0%) |
| tool: calculate_fine | 3 (0%) | 1 (0%) | 1 (0%) |
| verify | 1 (0%) | 1 (0%) | 1 (0%) |

## Median latency by route

| Route | c=1 | c=4 | c=8 |
|---|---|---|---|
| out_of_scope | 0.7 s (n=1) | 0.9 s (n=5) | 1.2 s (n=4) |
| simple | 4.5 s (n=13) | 5.8 s (n=65) | 7.7 s (n=65) |
| complex | 9.5 s (n=6) | 10.8 s (n=30) | 13.3 s (n=31) |
