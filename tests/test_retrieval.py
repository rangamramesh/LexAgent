def test_hybrid_finds_recruitment_annex(retriever):
    hits = retriever.search("AI for screening job applications and recruitment", k=4)
    assert "AI Act, Annex III" in [h.chunk.citation for h in hits]


def test_explicit_article_lookup_ranks_first(retriever):
    hits = retriever.search("What does Art. 22 say?", ["gdpr"], k=3)
    assert hits[0].chunk.citation == "GDPR, Art. 22"
    assert "lookup" in hits[0].sources


def test_regulation_filter(retriever):
    hits = retriever.search("risk", ["gdpr"], k=5)
    assert hits and all(h.chunk.regulation == "gdpr" for h in hits)
