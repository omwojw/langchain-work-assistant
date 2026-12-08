from src import config, ingest


def test_load_documents_skips_readme_and_uses_relative_source(tmp_path, monkeypatch):
    (tmp_path / "README.md").write_text("안내문", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.md").write_text("# 제목\n본문", encoding="utf-8")
    (tmp_path / "b.txt").write_text("텍스트", encoding="utf-8")
    (tmp_path / "ignore.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    docs = ingest.load_documents()

    # source 는 DATA_DIR 기준 상대 경로 — 에이전트의 source 필터가 이 값에 의존한다
    assert sorted(d.metadata["source"] for d in docs) == ["b.txt", "sub/a.md"]


def test_split_documents_respects_chunk_size():
    from langchain_core.documents import Document
    doc = Document(page_content="가나다라마 " * 200, metadata={"source": "x.md"})
    chunks = ingest.split_documents([doc], chunk_size=100, chunk_overlap=10)
    assert len(chunks) > 1
    assert all(len(c.page_content) <= 100 for c in chunks)
    assert all(c.metadata["source"] == "x.md" for c in chunks)


def test_sample_data_has_documents():
    sources = {d.metadata["source"] for d in ingest.load_documents()}
    assert "README.md" not in sources
    assert "hr_leave_policy.md" in sources
