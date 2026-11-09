from lexagent.ingest.chunker import Chunk, chunk_regulation


def test_articles_recitals_annexes(chunks):
    cites = {c.citation for c in chunks}
    assert {"AI Act, Art. 6", "AI Act, Annex III", "AI Act, Recital 1", "GDPR, Art. 22", "GDPR, Recital 71"} <= cites


def test_article_metadata(chunks):
    art6 = next(c for c in chunks if c.citation == "AI Act, Art. 6")
    assert art6.title.startswith("Classification rules")
    assert art6.chapter.startswith("Chapter III")
    annex = next(c for c in chunks if c.kind == "annex")
    assert annex.chapter == ""


def test_long_articles_are_split_but_keep_ref():
    body = "\n".join(f"{i}. " + "x" * 400 for i in range(1, 10))
    text = f"HAVE ADOPTED THIS REGULATION:\nArticle 7\nLong article\n{body}"
    parts = chunk_regulation(text, "gdpr")
    assert len(parts) > 1 and {p.ref for p in parts} == {"7"}
    assert len({p.id for p in parts}) == len(parts)


def test_ids_are_stable():
    a = Chunk("gdpr", "article", "22", "t", "x")
    b = Chunk("gdpr", "article", "22", "t", "y")
    assert a.id == b.id


def test_eurlex_html_parsing():
    from lexagent.ingest.download import html_to_text
    html = """<html><body>
    <p>Whereas:</p><table><tr><td>(1)</td><td>The purpose of this Regulation.</td></tr></table>
    <p>HAVE ADOPTED THIS REGULATION:</p>
    <p class="oj-ti-section-1">CHAPTER III</p><p>HIGH-RISK AI SYSTEMS</p>
    <p class="oj-ti-art">Article 1</p><p class="oj-sti-art">Subject matter</p>
    <p class="oj-ti-art">Article 6</p><p class="oj-sti-art">Classification rules</p>
    <table><tr><td>1.</td><td>An AI system shall be high-risk where</td></tr>
    <tr><td>(a)</td><td>it is a safety component.</td></tr></table>
    </body></html>"""
    chunks = chunk_regulation(html_to_text(html), "ai_act")
    art6 = next(c for c in chunks if c.ref == "6")
    assert art6.text.splitlines() == ["1. An AI system shall be high-risk where", "(a) it is a safety component."]
    assert any(c.kind == "recital" and c.text == "The purpose of this Regulation." for c in chunks)
