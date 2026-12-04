"""Download pinned source documents and check that they are what we expect.

The raw XHTML is stored gzip-compressed in `data/raw/`, with a manifest recording where
and when it came from. Two checksums are kept: one of the raw bytes, and one of the
extracted text. The publisher may regenerate the HTML (new converter version) without
the law changing, so a raw checksum change alone is reported but not treated as an error;
a text checksum change is.
"""

import gzip
import hashlib
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx
from lxml import html

from aiact.corpus.sources import Source

log = logging.getLogger(__name__)

MANIFEST = "manifest.json"


class DownloadError(RuntimeError):
    pass


@dataclass
class ManifestEntry:
    key: str
    celex: str
    language: str
    title: str
    url: str
    file: str
    fetched_at: str
    raw_sha256: str
    text_sha256: str
    articles: int
    annexes: int


def fetch(source: Source, timeout_s: float = 60.0, retries: int = 3) -> bytes:
    """Fetch the XHTML rendition of a document from the EU Publications Office."""
    headers = {
        "Accept": "application/xhtml+xml",
        "Accept-Language": source.language,
        "User-Agent": "aiact-corpus-downloader/0.1",
    }
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = httpx.get(
                source.url, headers=headers, follow_redirects=True, timeout=timeout_s
            )
            response.raise_for_status()
            if "html" not in response.headers.get("content-type", ""):
                raise DownloadError(f"unexpected content type {response.headers['content-type']}")
            return response.content
        except (httpx.HTTPError, DownloadError) as error:
            last_error = error
            log.warning("attempt %d/%d failed: %s", attempt, retries, error)
    raise DownloadError(f"could not fetch {source.url}: {last_error}")


def extract_text(raw: bytes) -> str:
    """Visible text of the document with whitespace normalised; the basis of the text checksum."""
    tree = html.fromstring(raw)
    return " ".join(" ".join(tree.itertext()).split())


def count_structure(raw: bytes) -> tuple[int, int]:
    """Number of articles and annexes, identified by their element IDs (art_6, anx_III)."""
    tree = html.fromstring(raw)
    ids = tree.xpath("//@id")
    articles = {i for i in ids if i.startswith("art_") and "." not in i}
    annexes = {i for i in ids if i.startswith("anx_") and "." not in i}
    return len(articles), len(annexes)


def validate(source: Source, raw: bytes) -> tuple[int, int]:
    articles, annexes = count_structure(raw)
    if (articles, annexes) != (source.expected_articles, source.expected_annexes):
        raise DownloadError(
            f"{source.key}: found {articles} articles and {annexes} annexes, expected "
            f"{source.expected_articles} and {source.expected_annexes}"
        )
    return articles, annexes


def load_manifest(raw_dir: Path) -> dict[str, dict]:
    path = raw_dir / MANIFEST
    return json.loads(path.read_text()) if path.exists() else {}


def read_raw(raw_dir: Path, source: Source) -> bytes:
    return gzip.decompress((raw_dir / source.filename).read_bytes())


def download(source: Source, raw_dir: Path, force: bool = False) -> ManifestEntry:
    """Download one source unless a verified copy exists; return its manifest entry."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(raw_dir)
    previous = manifest.get(source.key)
    path = raw_dir / source.filename

    if path.exists() and previous and not force:
        raw = read_raw(raw_dir, source)
        if hashlib.sha256(extract_text(raw).encode()).hexdigest() == previous["text_sha256"]:
            log.info("%s: verified local copy, skipping download", source.key)
            return ManifestEntry(**previous)
        log.warning("%s: local copy does not match the manifest, downloading again", source.key)

    raw = fetch(source)
    articles, annexes = validate(source, raw)
    text_sha = hashlib.sha256(extract_text(raw).encode()).hexdigest()

    if previous and previous["text_sha256"] != text_sha:
        raise DownloadError(
            f"{source.key}: downloaded text differs from the pinned version "
            f"({text_sha[:12]} vs {previous['text_sha256'][:12]}). "
            "Inspect the change before updating the manifest."
        )

    # mtime=0 makes the gzip output identical for identical input.
    path.write_bytes(gzip.compress(raw, mtime=0))
    entry = ManifestEntry(
        key=source.key,
        celex=source.celex,
        language=source.language,
        title=source.title,
        url=source.url,
        file=source.filename,
        fetched_at=datetime.now(UTC).isoformat(timespec="seconds"),
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        text_sha256=text_sha,
        articles=articles,
        annexes=annexes,
    )
    if previous and previous["raw_sha256"] != entry.raw_sha256:
        log.warning("%s: raw HTML changed but the text is identical", source.key)
    manifest[source.key] = asdict(entry)
    (raw_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    log.info("%s: saved %s (%d articles, %d annexes)", source.key, path, articles, annexes)
    return entry
