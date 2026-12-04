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
