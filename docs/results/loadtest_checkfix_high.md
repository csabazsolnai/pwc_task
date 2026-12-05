# Load test

Levels 16:100,32:100; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 16 | 100 | 0 | 10.4 s | 21.1 s | 23.1 s | 25.9 s | 28.5 s | 74.3/min | 4.8 | 13.1 / 16 | 3 | 100% | 623 |
| 32 | 100 | 0 | 21.2 s | 40.1 s | 50.0 s | 59.3 s | 59.6 s | 69.5/min | 5.0 | 12.8 / 19 | 20 | 100% | 603 |

## Where the time goes (mean per request, ms)

| Component | c=16 | c=32 |
|---|---|---|
| synthesize | 6,764 (56%) | 10,690 (45%) |
| analyze | 2,091 (17%) | 4,664 (19%) |
| tool: classify_risk | 1,169 (10%) | 1,776 (7%) |
| search: grade | 1,153 (9%) | 4,584 (19%) |
| plan | 776 (6%) | 1,570 (7%) |
| search: retrieval | 110 (1%) | 119 (0%) |
| search: rewrite | 83 (1%) | 504 (2%) |
| search: expand | 12 (0%) | 11 (0%) |
| tool: get_deadline | 3 (0%) | 2 (0%) |
| tool: calculate_fine | 1 (0%) | 1 (0%) |
| verify | 1 (0%) | 1 (0%) |

## Median latency by route

| Route | c=16 | c=32 |
|---|---|---|
| out_of_scope | 1.9 s (n=6) | 4.7 s (n=3) |
| simple | 9.8 s (n=66) | 20.1 s (n=67) |
| complex | 20.5 s (n=28) | 34.5 s (n=30) |
