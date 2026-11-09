"""Download the official regulation texts from EUR-Lex and save them as plain text.

If EUR-Lex blocks the automated request, save the page from your browser as
`data/raw/<id>.html` (e.g. data/raw/gdpr.html) and re-run `lexagent ingest`.
"""
from __future__ import annotations

import re
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from .sources import SOURCES, Source

MARKER_RE = re.compile(r"^(\(?\d+[a-z]?\)|\d+\.|\([a-z]{1,4}\)|[—–-])$")


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()
    lines = [ln.strip() for ln in soup.get_text("\n").splitlines() if ln.strip()]
    # EUR-Lex puts list markers ("1.", "(a)", "(12)") in their own table cell; glue them to their text.
    out: list[str] = []
    for ln in lines:
        if out and MARKER_RE.match(out[-1]):
            out[-1] = f"{out[-1]} {ln}"
        else:
            out.append(ln)
    return "\n".join(out)


def download(source: Source, out_dir: Path, force: bool = False) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{source.id}.txt"
    manual = out_dir / f"{source.id}.html"
    if path.exists() and not force:
        return path
    if manual.exists():
        html = manual.read_text(encoding="utf-8", errors="ignore")
    else:
        r = httpx.get(source.url, timeout=120, follow_redirects=True,
                      headers={"User-Agent": "Mozilla/5.0 (LexAgent research project)"})
        r.raise_for_status()
        html = r.text
    text = html_to_text(html)
    if not re.search(r"^Article 1$", text, flags=re.M):
        raise RuntimeError(
            f"EUR-Lex returned an unexpected page for {source.id}. Open {source.url} in your browser, "
            f"save it as {manual}, and re-run `lexagent ingest`."
        )
    path.write_text(text, encoding="utf-8")
    return path


def download_all(out_dir: Path, ids: list[str] | None = None, force: bool = False) -> list[Path]:
    return [download(SOURCES[i], out_dir, force) for i in (ids or list(SOURCES))]
