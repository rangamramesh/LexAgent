"""Downloader fallbacks, with HTTP faked: EUR-Lex bot challenge → CELLAR."""
import httpx
import pytest

from lexagent.ingest import download as dl
from lexagent.ingest.sources import SOURCES

ACT = "<html><body><p>REGULATION (EU) 2016/679</p><p>Article 1</p><p>Subject-matter</p></body></html>"
CHALLENGE = "<html><body><p>Please enable JavaScript to continue.</p></body></html>"


class Resp:
    def __init__(self, url, status=200, text=""):
        self.url, self.status_code, self.text = httpx.URL(url), status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError("err", request=httpx.Request("GET", str(self.url)), response=None)


def fake_get(routes, seen):
    def get(url, **kw):
        seen.append((url, kw.get("headers", {}).get("Accept")))
        for prefix, resp in routes:
            if url.startswith(prefix):
                return resp(url, kw)
        raise AssertionError(f"unexpected request {url}")
    return get


def test_falls_back_to_cellar_when_eurlex_shows_a_challenge(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(dl.httpx, "get", fake_get([
        ("https://eur-lex.europa.eu", lambda u, kw: Resp(u, 202, CHALLENGE)),
        ("https://publications.europa.eu", lambda u, kw: Resp(u, 200, ACT)),
    ], seen))
    path = dl.download(SOURCES["gdpr"], tmp_path)
    assert "Article 1" in path.read_text()
    assert seen[1] == ("https://publications.europa.eu/resource/celex/32016R0679", "application/xhtml+xml")


def test_cellar_multiple_choices_follows_html_link(tmp_path, monkeypatch):
    listing = '<a href="/resource/cellar/abc/DOC_1.pdf">pdf</a><a href="/resource/cellar/abc/DOC_1.xhtml">xhtml</a>'
    seen = []
    monkeypatch.setattr(dl.httpx, "get", fake_get([
        ("https://eur-lex.europa.eu", lambda u, kw: Resp(u, 202, CHALLENGE)),
        ("https://publications.europa.eu/resource/celex", lambda u, kw: Resp(u, 300, listing)),
        ("https://publications.europa.eu/resource/cellar/abc/DOC_1.xhtml", lambda u, kw: Resp(u, 200, ACT)),
    ], seen))
    assert "Article 1" in dl.download(SOURCES["gdpr"], tmp_path).read_text()


def test_clear_error_when_every_source_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(dl.httpx, "get", fake_get([
        ("https://", lambda u, kw: Resp(u, 200, CHALLENGE)),
    ], []))
    with pytest.raises(RuntimeError, match=r"EUR-Lex: unexpected page.*CELLAR: unexpected page.*save it as"):
        dl.download(SOURCES["gdpr"], tmp_path)


def test_non_breaking_space_in_article_heading_is_accepted(tmp_path, monkeypatch):
    nbsp_act = ACT.replace("Article 1", "Article\u00a01")
    monkeypatch.setattr(dl.httpx, "get", fake_get([
        ("https://eur-lex.europa.eu", lambda u, kw: Resp(u, 200, nbsp_act)),
    ], []))
    text = dl.download(SOURCES["gdpr"], tmp_path).read_text()
    assert "Article 1" in text and "\u00a0" not in text
