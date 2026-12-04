"""Command-line entry point: `aiact <command>`."""

import logging
from pathlib import Path

import click

from aiact.corpus.download import download as download_source
from aiact.corpus.download import read_raw
from aiact.corpus.parse import Provision, parse
from aiact.corpus.sources import AI_ACT_EN, SOURCES


@click.group()
@click.option("-v", "--verbose", is_flag=True, help="Show debug logging.")
def cli(verbose: bool) -> None:
    """EU AI Act agentic RAG assistant."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


@cli.command()
@click.option(
    "--raw-dir", type=click.Path(path_type=Path), default=Path("data/raw"), show_default=True
)
@click.option("--force", is_flag=True, help="Download again even if a verified copy exists.")
def download(raw_dir: Path, force: bool) -> None:
    """Download the pinned source documents into RAW_DIR."""
    for source in SOURCES.values():
        entry = download_source(source, raw_dir, force=force)
        click.echo(
            f"{entry.key}: {entry.articles} articles, {entry.annexes} annexes ({entry.file})"
        )


def _format(p: Provision) -> str:
    flag = " [amended by 2026/1744]" if p.amended else ""
    header = f"## {p.ref} — {p.title}{flag}"
    meta = f"_{p.chapter}_\n\n" if p.chapter else ""
    return f"{header}\n\n{meta}{p.text}\n"


@cli.command()
@click.argument("refs", nargs=-1)
@click.option(
    "--raw-dir", type=click.Path(path_type=Path), default=Path("data/raw"), show_default=True
)
@click.option("--out", type=click.Path(path_type=Path), help="Write all provisions to this file.")
def show(refs: tuple[str, ...], raw_dir: Path, out: Path | None) -> None:
    """Print parsed provisions, e.g. `aiact show "Article 6" "Annex III"`.

    A reference matches itself and its parts: "Article 6" shows 6(1), 6(1a), ...
    """
    provisions = parse(read_raw(raw_dir, AI_ACT_EN))
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("\n".join(_format(p) for p in provisions), encoding="utf-8")
        click.echo(f"wrote {len(provisions)} provisions to {out}")
    for ref in refs:
        matches = [
            p for p in provisions if p.ref == ref or p.ref.startswith((f"{ref}(", f"{ref},"))
        ]
        if not matches:
            raise click.ClickException(f"no provision matches {ref!r}")
        click.echo("\n".join(_format(p) for p in matches))


@cli.command()
@click.option(
    "--raw-dir", type=click.Path(path_type=Path), default=Path("data/raw"), show_default=True
)
@click.option("--force", is_flag=True, help="Rebuild even if the index is up to date.")
def ingest(raw_dir: Path, force: bool) -> None:
    """Parse, chunk, embed and index the corpus in Postgres."""
    import time

    from aiact.config import get_settings
    from aiact.corpus.chunk import chunk
    from aiact.corpus.download import load_manifest
    from aiact.index import questions as generated_questions
    from aiact.index import store
    from aiact.index.models import embed

    chunks = chunk(parse(read_raw(raw_dir, AI_ACT_EN)))
    questions: dict[str, list[str]] = {}
    if get_settings().index_questions:
        questions = generated_questions.questions_for(chunks, generated_questions.load_cache())
        missing = sum(not q for q in questions.values())
        if missing:
            click.echo(
                f"warning: {missing} chunks have no generated questions; "
                "run `aiact generate-questions` (needs the LLM)"
            )
    corpus_sha = load_manifest(raw_dir)[AI_ACT_EN.key]["text_sha256"]
    fingerprint = store.fingerprint(corpus_sha, chunks, questions)
    with store.connect() as conn:
        if not force and store.current_fingerprint(conn) == fingerprint:
            click.echo(f"index up to date ({store.count(conn)} chunks)")
            return
        start = time.perf_counter()
        vectors = embed([store.index_text(c, questions.get(c.id, [])) for c in chunks])
        click.echo(f"embedded {len(chunks)} chunks in {time.perf_counter() - start:.0f} s")
        store.rebuild(conn, chunks, questions, vectors, fingerprint)
        click.echo(f"indexed {store.count(conn)} chunks")


@cli.command(name="generate-questions")
@click.option(
    "--raw-dir", type=click.Path(path_type=Path), default=Path("data/raw"), show_default=True
)
def generate_questions(raw_dir: Path) -> None:
    """Generate search questions for each chunk with the LLM (cached; run before ingest)."""
    from aiact.corpus.chunk import chunk
    from aiact.index import questions as generated_questions

    chunks = chunk(parse(read_raw(raw_dir, AI_ACT_EN)))
    cache = generated_questions.generate(chunks)
    empty = sum(not v["questions"] for v in cache.values())
    click.echo(f"{len(cache)} chunks in {generated_questions.CACHE} ({empty} without questions)")


@cli.group(name="eval")
def eval_group() -> None:
    """Evaluations: one per component, plus end to end (see eval/README.md)."""


@eval_group.command(name="retrieval")
@click.option("--set", "set_name", default="dev", show_default=True, help="dev, test or a path.")
@click.option("--rerank", is_flag=True, help="Also evaluate the reranker (slow on CPU).")
@click.option("--subgraph", is_flag=True, help="Also evaluate the RAG subgraph (needs the LLM).")
@click.option(
    "--regenerate-queries", is_flag=True, help="Ask the planner again for its search queries."
)
@click.option(
    "--out-dir",
    type=click.Path(path_type=Path),
    default=Path("docs/results"),
    show_default=True,
)
def eval_retrieval(
    set_name: str, rerank: bool, subgraph: bool, regenerate_queries: bool, out_dir: Path
) -> None:
    """Score the retriever against each question's `retrieval` labels."""
    import json

    from aiact.eval import retrieval
    from aiact.eval.dataset import load_set

    name, questions = load_set(set_name)
    result = retrieval.run(
        name, questions, rerank=rerank, regenerate=regenerate_queries, subgraph=subgraph
    )
    text = retrieval.report(result)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"retrieval_{name}.md").write_text(text, encoding="utf-8")
    (out_dir / f"retrieval_{name}.json").write_text(
        json.dumps(retrieval.to_json(result), indent=2) + "\n", encoding="utf-8"
    )
    click.echo(text)


@cli.command()
@click.argument("question")
@click.option("--trace/--no-trace", default=True, help="Show each step with its timing.")
def ask(question: str, trace: bool) -> None:
    """Ask the agent a question (needs vLLM and the index)."""
    import json
    import time

    from aiact.agent.graph import build_agent_graph, final_answer

    graph = build_agent_graph()
    start = time.perf_counter()
    state: dict = {}
    # "updates" gives each node's changes (for the trace); "values" the full state after
    # each step, with the reducers applied (evidence and results accumulate).
    for mode, chunk in graph.stream({"question": question}, stream_mode=["updates", "values"]):
        if mode == "values":
            state = chunk
        elif trace:
            for change in chunk.values():
                for entry in (change or {}).get("trace", []):
                    info = {k: v for k, v in entry.items() if k not in ("node", "ms")}
                    click.echo(
                        f"[{entry['node']:<10} {entry['ms']:>6} ms] "
                        + json.dumps(info, ensure_ascii=False, default=str)[:300]
                    )
    click.echo("")
    click.echo(final_answer(state))
    click.echo(f"\n({time.perf_counter() - start:.1f} s)")
