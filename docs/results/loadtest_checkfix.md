# Load test

Levels 1:20,4:100,8:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | 0 | 4.0 s | 9.7 s | 9.7 s | 10.2 s | 10.2 s | 11.6/min | 4.8 | 0.9 / 1 | 0 | 11% | 102 |
| 4 | 100 | 0 | 5.4 s | 10.9 s | 11.3 s | 14.0 s | 15.8 s | 38.0/min | 4.9 | 3.5 / 4 | 2 | 35% | 317 |
| 8 | 100 | 0 | 6.9 s | 14.1 s | 15.5 s | 17.0 s | 18.0 s | 56.9/min | 4.9 | 7.1 / 8 | 3 | 67% | 487 |

## Where the time goes (mean per request, ms)

| Component | c=1 | c=4 | c=8 |
|---|---|---|---|
| synthesize | 3,003 (58%) | 3,584 (58%) | 4,572 (56%) |
| analyze | 745 (14%) | 981 (16%) | 1,312 (16%) |
| tool: classify_risk | 520 (10%) | 487 (8%) | 765 (9%) |
| plan | 373 (7%) | 376 (6%) | 585 (7%) |
| search: grade | 315 (6%) | 491 (8%) | 678 (8%) |
| search: retrieval | 163 (3%) | 172 (3%) | 157 (2%) |
| search: expand | 29 (1%) | 23 (0%) | 22 (0%) |
| search: rewrite | 11 (0%) | 46 (1%) | 45 (1%) |
| tool: get_deadline | 5 (0%) | 4 (0%) | 5 (0%) |
| tool: calculate_fine | 2 (0%) | 1 (0%) | 1 (0%) |
| verify | 1 (0%) | 1 (0%) | 1 (0%) |

## Median latency by route

| Route | c=1 | c=4 | c=8 |
|---|---|---|---|
| out_of_scope | 0.7 s (n=1) | 0.9 s (n=5) | 1.1 s (n=4) |
| simple | 3.8 s (n=12) | 5.0 s (n=65) | 6.2 s (n=65) |
| complex | 8.7 s (n=7) | 9.4 s (n=30) | 12.7 s (n=31) |
