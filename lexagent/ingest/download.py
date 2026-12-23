"""Download the official regulation texts and save them as plain text.

Sources, in order:
1. a manually saved page `data/raw/<id>.html` (if present),
2. EUR-Lex,
3. the EU Publications Office's CELLAR repository (same official text, meant for programmatic
   access). EUR-Lex often answers automated requests from cloud servers (e.g. CI) with a bot
   challenge page; CELLAR is the fallback that makes unattended builds work.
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
    text = soup.get_text("\n").replace("\u00a0", " ").replace("\u202f", " ")  # OJ XHTML uses non-breaking spaces
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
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
        candidates = [("saved page", lambda: manual.read_text(encoding="utf-8", errors="ignore"))]
    else:
        candidates = [("EUR-Lex", lambda: _get(source.url)), ("CELLAR", lambda: _cellar(source.celex))]
    problems = []
    for name, fetch in candidates:
        try:
            text = html_to_text(fetch())
        except httpx.HTTPError as e:
            problems.append(f"{name}: {e}")
            continue
        if _looks_like_act(text):
            path.write_text(text, encoding="utf-8")
            return path
        preview = " ".join(text.split())[:160]
        problems.append(f"{name}: unexpected page [{len(text)} chars: {preview!r}]")
    raise RuntimeError(
        f"Could not get the text of {source.id} ({'; '.join(problems)}). Open {source.url} in your browser, "
        f"save it as {manual}, and re-run `lexagent ingest`."
    )


UA = {"User-Agent": "Mozilla/5.0 (LexAgent research project)"}
CELLAR_URL = "https://publications.europa.eu/resource/celex/{celex}"
CELLAR_FORMATS = ["application/xhtml+xml", "text/html"]


def _looks_like_act(text: str) -> bool:
    return bool(re.search(r"^Article\s+1\s*$", text, flags=re.M))


def _get(url: str, **headers: str) -> str:
    r = httpx.get(url, timeout=120, follow_redirects=True, headers={**UA, **headers})
    r.raise_for_status()
    return r.text


def _cellar(celex: str) -> str:
    """English (X)HTML of an act from CELLAR, the Publications Office's content repository.
    CELLAR content-negotiates on Accept / Accept-Language and redirects to the document;
    when an act has several files it answers 300 with a list of links instead."""
    last: Exception | None = None
    for fmt in CELLAR_FORMATS:
        try:
            r = httpx.get(CELLAR_URL.format(celex=celex), timeout=120, follow_redirects=True,
                          headers={**UA, "Accept": fmt, "Accept-Language": "eng"})
            if r.status_code == 300:
                links = re.findall(r'href="([^"]+)"', r.text)
                links = [l for l in links if re.search(r"\.(x?html?)$", l)] or links
                if not links:
                    raise httpx.HTTPError("CELLAR returned 300 without links")
                return _get(str(r.url.join(links[0])))
            r.raise_for_status()
            return r.text
        except httpx.HTTPError as e:
            last = e
    raise last or httpx.HTTPError("CELLAR request failed")


def download_all(out_dir: Path, ids: list[str] | None = None, force: bool = False) -> list[Path]:
    return [download(SOURCES[i], out_dir, force) for i in (ids or list(SOURCES))]
