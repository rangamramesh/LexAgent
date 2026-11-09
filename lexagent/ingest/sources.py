"""The regulations LexAgent knows about. Add more by appending a Source with its CELEX number."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    id: str          # short id used in metadata filters, e.g. "ai_act"
    name: str        # human label used in citations, e.g. "AI Act"
    celex: str       # EUR-Lex CELEX identifier
    title: str

    @property
    def url(self) -> str:
        return f"https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{self.celex}"


SOURCES: dict[str, Source] = {
    s.id: s
    for s in [
        Source("ai_act", "AI Act", "32024R1689", "Regulation (EU) 2024/1689 (Artificial Intelligence Act)"),
        Source("gdpr", "GDPR", "32016R0679", "Regulation (EU) 2016/679 (General Data Protection Regulation)"),
        Source("dsa", "DSA", "32022R2065", "Regulation (EU) 2022/2065 (Digital Services Act)"),
    ]
}
