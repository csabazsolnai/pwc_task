from aiact.index.store import StoredChunk
from aiact.rag.retrieve import explicit_refs, rrf


def _chunk(cid: str) -> StoredChunk:
    return StoredChunk(cid, 0, cid, "article", "1", None, None, "", None, False, "", "")


def test_explicit_refs():
    assert explicit_refs("What does Article 6(3) say about Annex III?") == [
        ("article", "6", "3"),
        ("annex", "III", None),
    ]
    assert explicit_refs("Art. 99(6a) and Article 4a") == [
        ("article", "99", "6a"),
        ("article", "4a", None),
    ]
    assert explicit_refs("Is our chatbot high-risk?") == []


def test_rrf_prefers_chunks_ranked_by_both_methods():
    a, b, c = _chunk("a"), _chunk("b"), _chunk("c")
    fused = rrf({"keyword": [a, b], "dense": [c, b]}, k=3)
    assert fused[0].chunk.id == "b"  # second in both lists beats first in one
    assert set(fused[0].sources) == {"keyword", "dense"}
    assert [h.chunk.id for h in fused[1:]] == ["a", "c"]


def test_bm25_terms_parse_tsvector_text():
    from aiact.index.bm25 import _terms

    assert _terms("'ai':1,7 'system':2 'provid':5") == {"ai": 2, "system": 1, "provid": 1}
