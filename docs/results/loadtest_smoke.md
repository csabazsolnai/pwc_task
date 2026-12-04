# Load test

Levels 2:6; questions from the dev, test and retrieval sets (shuffled, seed 0); one RTX 4090 shared by vLLM (Qwen3.5-9B FP8); embedder on CPU.

| Concurrency | Requests | Errors | p50 | p90 | p95 | p99 | Max | Throughput | LLM calls / request | vLLM running (mean / max) | vLLM waiting (max) | KV cache (max) | Generated tokens/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2 | 6 | 0 | 14.1 s | 14.4 s | 18.9 s | 18.9 s | 18.9 s | 8.3/min | 5.5 | 1.7 / 2 | 0 | 12% | 104 |

## Where the time goes (mean per request, ms)

| Component | c=2 |
|---|---|
| synthesize | 8,199 (64%) |
| verify | 2,452 (19%) |
| analyze | 1,186 (9%) |
| search: grade | 555 (4%) |
| search: retrieval | 158 (1%) |
| plan | 148 (1%) |
| search: expand | 28 (0%) |
| search: rewrite | 0 (0%) |

## Median latency by route

| Route | c=2 |
|---|---|
| out_of_scope | 1.2 s (n=1) |
| simple | 14.2 s (n=4) |
| complex | 18.9 s (n=1) |
