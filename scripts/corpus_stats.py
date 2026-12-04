"""Token-length statistics of the parsed corpus, to inform chunking.

Counts tokens with both tokenizers that matter: the LLM's (context budget) and the
embedder's (bge-m3; quality drops for very long inputs). Usage:

    python scripts/corpus_stats.py [--out docs/results/corpus_stats.md]
"""

import statistics
from collections import defaultdict
from pathlib import Path

import click
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from aiact.corpus.download import read_raw
from aiact.corpus.parse import Provision, parse
from aiact.corpus.sources import AI_ACT_EN

TOKENIZERS = {
    "Qwen3.5-9B": ("Qwen/Qwen3.5-9B", "c202236235762e1c871ad0ccb60c8ee5ba337b9a"),
    "bge-m3": ("BAAI/bge-m3", "main"),
}


def summarize(lengths: list[int]) -> dict[str, float]:
    q = (
        statistics.quantiles(lengths, n=20, method="inclusive")
        if len(lengths) > 1
        else lengths * 19
    )
    return {
        "n": len(lengths),
        "total": sum(lengths),
        "min": min(lengths),
        "median": statistics.median(lengths),
        "p90": q[17],
        "p95": q[18],
        "max": max(lengths),
    }


def table(rows: dict[str, dict[str, float]]) -> list[str]:
    cols = ["n", "total", "min", "median", "p90", "p95", "max"]
    out = ["| Unit | " + " | ".join(cols) + " |", "|---" * (len(cols) + 1) + "|"]
    for name, s in rows.items():
        out.append(f"| {name} | " + " | ".join(f"{s[c]:,.0f}" for c in cols) + " |")
    return out


def histogram(lengths: list[int], edges: list[int]) -> list[str]:
    out = ["| Tokens | Units |", "|---|---|"]
    lo = 0
    for hi in edges + [10**9]:
        n = sum(lo <= x < hi for x in lengths)
        label = f"{lo}–{hi - 1}" if hi < 10**9 else f"{lo}+"
        out.append(f"| {label} | {n} {'█' * max(1, round(40 * n / len(lengths))) if n else ''} |")
        lo = hi
    return out


@click.command()
@click.option("--raw-dir", type=click.Path(path_type=Path), default=Path("data/raw"))
@click.option("--out", type=click.Path(path_type=Path))
def main(raw_dir: Path, out: Path | None) -> None:
    provisions = parse(read_raw(raw_dir, AI_ACT_EN))
    tokenizers = {
        name: Tokenizer.from_file(hf_hub_download(repo, "tokenizer.json", revision=rev))
        for name, (repo, rev) in TOKENIZERS.items()
    }

    # Whole articles/annexes, by joining their parts.
    whole: dict[tuple[str, str], list[Provision]] = defaultdict(list)
    for p in provisions:
        whole[(p.kind, p.number)].append(p)

    lines = [
        "# Corpus statistics",
        "",
        f"Source: {AI_ACT_EN.title} (CELEX {AI_ACT_EN.celex}).",
        "",
        f"- Provisions parsed: {len(provisions)} "
        f"({sum(p.kind == 'article' for p in provisions)} article paragraphs, "
        f"{sum(p.kind == 'annex' for p in provisions)} annex points)",
        f"- Articles: {sum(k == 'article' for k, _ in whole)}, annexes: "
        f"{sum(k == 'annex' for k, _ in whole)}",
        f"- Amended by Regulation (EU) 2026/1744: {sum(p.amended for p in provisions)} provisions",
        "",
    ]
    for tok_name, tok in tokenizers.items():
        count = lambda text, tok=tok: len(tok.encode(text, add_special_tokens=False).ids)  # noqa: E731
        para = [count(p.text) for p in provisions if p.kind == "article"]
        points = [count(p.text) for p in provisions if p.kind == "annex"]
        arts = [count(" ".join(x.text for x in v)) for (k, _), v in whole.items() if k == "article"]
        anxs = [count(" ".join(x.text for x in v)) for (k, _), v in whole.items() if k == "annex"]
        lines += [
            f"## Tokens ({tok_name} tokenizer)",
            "",
            *table(
                {
                    "Article paragraph": summarize(para),
                    "Annex point": summarize(points),
                    "Whole article": summarize(arts),
                    "Whole annex": summarize(anxs),
                }
            ),
            "",
            "Paragraphs and annex points together:",
            "",
            *histogram(para + points, [50, 100, 200, 400, 800, 1600]),
            "",
        ]
        if tok_name == "bge-m3":
            longest = sorted(provisions, key=lambda p: -count(p.text))[:10]
            lines += ["Longest units:", ""]
            lines += [f"- {p.ref}: {count(p.text):,} tokens" for p in longest]
            lines.append("")

    report = "\n".join(lines)
    click.echo(report)
    if out:
        out.write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
