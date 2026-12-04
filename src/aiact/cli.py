"""Command-line entry point: `aiact <command>`."""

import click


@click.group()
def cli() -> None:
    """EU AI Act agentic RAG assistant."""
