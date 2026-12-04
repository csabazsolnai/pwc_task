# Load test

Levels 1:20,4:100,8:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 20 | 0 | 7.4 s | 14.6 s | 17.2 s | 22.4 s | 22.4 s | 6.6/min | 4.9 | 0.9 / 1 | 0 | 9% | 62 |
| 4 | 100 | 0 | 9.5 s | 15.8 s | 17.4 s | 23.0 s | 23.2 s | 23.4/min | 5.5 | 3.8 / 4 | 1 | 20% | 228 |
| 8 | 100 | 0 | 13.0 s | 20.2 s | 21.7 s | 26.3 s | 27.0 s | 35.9/min | 5.6 | 7.5 / 8 | 1 | 39% | 360 |

## Where the time goes (mean per request, ms)

| Component | c=1 | c=4 | c=8 |
|---|---|---|---|
| synthesize | 5,500 (61%) | 6,700 (67%) | 8,584 (66%) |
| analyze | 1,235 (14%) | 1,315 (13%) | 1,703 (13%) |
| tool: classify_risk | 1,089 (12%) | 634 (6%) | 928 (7%) |
| plan | 554 (6%) | 485 (5%) | 741 (6%) |
| search: grade | 466 (5%) | 614 (6%) | 816 (6%) |
| search: retrieval | 179 (2%) | 182 (2%) | 184 (1%) |
| search: expand | 29 (0%) | 27 (0%) | 26 (0%) |
| search: rewrite | 18 (0%) | 37 (0%) | 54 (0%) |
| tool: get_deadline | 5 (0%) | 4 (0%) | 6 (0%) |
| tool: calculate_fine | 3 (0%) | 1 (0%) | 1 (0%) |
| verify | 1 (0%) | 1 (0%) | 1 (0%) |

## Median latency by route

| Route | c=1 | c=4 | c=8 |
|---|---|---|---|
| out_of_scope | 1.2 s (n=1) | 1.3 s (n=5) | 1.8 s (n=4) |
| simple | 6.8 s (n=13) | 8.3 s (n=67) | 10.8 s (n=66) |
| complex | 13.2 s (n=6) | 14.9 s (n=28) | 18.9 s (n=30) |
