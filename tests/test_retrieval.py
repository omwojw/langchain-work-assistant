from src.retrieval import HybridRetriever, tokenize_ko


def test_tokenize_keeps_error_codes_whole():
    tokens = tokenize_ko("PAY-E2107 에러가 뭐야?")
    assert "pay-e2107" in tokens
    assert "에러" in tokens


def test_tokenize_drops_particles():
    assert "는" not in tokenize_ko("병가는 며칠이야")


def test_bm25_finds_exact_code(vectorstore, chunks):
    r = HybridRetriever(vectorstore, chunks)
    top = r.search("PAY-E2107", k=1, mode="bm25")
    assert top[0].metadata["source"] == "runbook.md"
    assert "PAY-E2107" in top[0].page_content


def test_source_filter_applies_to_every_mode(vectorstore, chunks):
    r = HybridRetriever(vectorstore, chunks)
    for mode in ("vector", "bm25", "hybrid"):
        docs = r.search("휴가 며칠", k=5, source="leave.md", mode=mode)
        assert docs, mode
        assert all(d.metadata["source"] == "leave.md" for d in docs), mode


def test_hybrid_returns_k_unique_chunks(vectorstore, chunks):
    r = HybridRetriever(vectorstore, chunks)
    docs = r.search("출장 일비", k=3, mode="hybrid")
    assert len(docs) == 3
    assert len({d.page_content for d in docs}) == 3


def test_from_vectorstore_rebuilds_bm25_from_stored_chunks(vectorstore, chunks):
    r = HybridRetriever.from_vectorstore(vectorstore)
    assert len(r.docs) == len(chunks)
    assert r.search("온콜 수당", k=1, mode="bm25")[0].page_content == chunks[3].page_content
