"""External tools the agent can call. Web search is optional and free (DuckDuckGo via `ddgs`)."""
from __future__ import annotations


def web_search(query: str, max_results: int = 4) -> list[dict]:
    try:
        from ddgs import DDGS
    except ImportError:
        print("[lexagent] web search needs `pip install lexagent[web]`; skipping")
        return []
    try:
        return list(DDGS().text(query, max_results=max_results))
    except Exception as e:
        print(f"[lexagent] web search failed: {e}")
        return []
