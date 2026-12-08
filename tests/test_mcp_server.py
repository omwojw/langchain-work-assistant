"""우리가 만든 문서 검색 MCP 서버의 도구 함수 (실제 임베딩 모델 대신 가짜 검색기)."""
from langchain_core.documents import Document

import src.mcp_server as server


class FakeRetriever:
    def search(self, query, k, source=None, mode="vector"):
        self.last = (query, k, source)
        return [Document(page_content="온콜 수당은 주당 20만 원", metadata={"source": "incident_runbook.md"})]


def test_list_documents_excludes_readme():
    names = server.list_documents()
    assert "README.md" not in names and "hr_leave_policy.md" in names


def test_search_documents_returns_source_and_clamps_k(monkeypatch):
    fake = FakeRetriever()
    monkeypatch.setattr(server, "get_retriever", lambda: fake)
    out = server.search_documents("당직 수당", k=50)
    assert out == [{"source": "incident_runbook.md", "content": "온콜 수당은 주당 20만 원"}]
    assert fake.last == ("당직 수당", 10, None)
