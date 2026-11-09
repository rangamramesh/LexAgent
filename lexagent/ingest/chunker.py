"""Structure-aware chunking of EU regulations.

Legal text is chunked by *article*, *recital* and *annex*, never by fixed token windows,
so every chunk can be cited precisely ("AI Act, Art. 6"). Long articles are split on
paragraph boundaries but keep their article metadata.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .sources import SOURCES

ARTICLE_RE = re.compile(r"^Article\s+(\d+[a-z]?)\s*$")
CHAPTER_RE = re.compile(r"^CHAPTER\s+([IVXLC]+)\s*$")
ANNEX_RE = re.compile(r"^ANNEX\s+([IVXLC]+)\s*$")
RECITAL_RE = re.compile(r"^\((\d+)\)\s*(.*)$")
RECITALS_START = "Whereas:"
ENACTING_START = re.compile(r"HAVE ADOPTED THIS (REGULATION|DIRECTIVE)")
MAX_CHARS = 1800


@dataclass
class Chunk:
    regulation: str          # source id, e.g. "gdpr"
    kind: str                # "article" | "recital" | "annex"
    ref: str                 # "6", "(47)", "III"
    title: str
    text: str
    chapter: str = ""
    part: int = 0            # sub-chunk index for long articles
    id: str = field(default="")

    def __post_init__(self):
        if not self.id:
            raw = f"{self.regulation}|{self.kind}|{self.ref}|{self.part}"
            self.id = str(uuid.UUID(hashlib.md5(raw.encode()).hexdigest()))  # Qdrant wants UUIDs

    @property
    def citation(self) -> str:
        name = SOURCES[self.regulation].name if self.regulation in SOURCES else self.regulation
        prefix = {"article": "Art.", "recital": "Recital", "annex": "Annex"}[self.kind]
        ref = self.ref.strip("()")
        return f"{name}, {prefix} {ref}"

    def embed_text(self) -> str:
        """Text that is embedded/indexed: citation + title give the vector strong anchors."""
        return f"{self.citation}. {self.title}\n{self.text}"


def _split_long(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    parts, cur = [], ""
    for para in text.split("\n"):
        if cur and len(cur) + len(para) + 1 > max_chars:
            parts.append(cur)
            cur = para
        else:
            cur = f"{cur}\n{para}" if cur else para
    if cur:
        parts.append(cur)
    return parts


def chunk_regulation(text: str, regulation: str) -> list[Chunk]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    chunks: list[Chunk] = []

    # 1) Recitals: between "Whereas:" and "HAVE ADOPTED THIS REGULATION"
    try:
        start = lines.index(RECITALS_START)
    except ValueError:
        start = -1
    end = next((i for i, ln in enumerate(lines) if ENACTING_START.search(ln)), -1)
    if 0 <= start < end:
        cur_ref, buf = None, []
        for ln in lines[start + 1 : end]:
            m = RECITAL_RE.match(ln)
            if m:
                if cur_ref:
                    chunks.append(Chunk(regulation, "recital", f"({cur_ref})", "", " ".join(buf)))
                cur_ref, buf = m.group(1), [m.group(2)] if m.group(2) else []
            elif cur_ref:
                buf.append(ln)
        if cur_ref:
            chunks.append(Chunk(regulation, "recital", f"({cur_ref})", "", " ".join(buf)))

    # 2) Articles and annexes
    body = lines[end + 1 :] if end >= 0 else lines
    chapter, kind, ref, title, buf = "", None, None, "", []

    def flush():
        if kind and buf:
            for i, part in enumerate(_split_long("\n".join(buf))):
                chunks.append(Chunk(regulation, kind, ref, title, part, chapter, i))

    i = 0
    while i < len(body):
        ln = body[i]
        if (m := CHAPTER_RE.match(ln)):
            flush(); kind, buf = None, []
            chapter = f"Chapter {m.group(1)}"
            if i + 1 < len(body):
                chapter += f": {body[i + 1]}"
                i += 1
        elif (m := ARTICLE_RE.match(ln)) or (m2 := ANNEX_RE.match(ln)):
            flush()
            kind = "article" if m else "annex"
            ref = (m or m2).group(1)
            if kind == "annex":
                chapter = ""  # annexes sit outside the chapter structure
            title = body[i + 1] if i + 1 < len(body) else ""
            buf = []
            i += 1  # skip title line
        elif kind:
            buf.append(ln)
        i += 1
    flush()

    # EUR-Lex pages repeat article headings in the table of contents; keep the longest version.
    best: dict[str, Chunk] = {}
    for c in chunks:
        if c.id not in best or len(c.text) > len(best[c.id].text):
            best[c.id] = c
    return list(best.values())


def save_chunks(chunks: list[Chunk], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")


def load_chunks(path: Path) -> list[Chunk]:
    with path.open(encoding="utf-8") as f:
        return [Chunk(**json.loads(line)) for line in f if line.strip()]
