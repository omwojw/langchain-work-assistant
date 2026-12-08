"""웹 API 의 NDJSON 이벤트 형식 검증 (index.html 이 이 형식에 의존)."""
import json

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

import src.web as web


class FakeAgent:
    async def astream(self, inputs, cfg, stream_mode):
        assert cfg["configurable"]["thread_id"] == "t1"
        yield "updates", {"model": {"messages": [AIMessage(content="", tool_calls=[
            {"name": "search_documents", "args": {"query": "병가"}, "id": "1"}])]}}
        yield "messages", (AIMessageChunk(content="병가는 "), {"langgraph_node": "model"})
        yield "messages", (AIMessageChunk(content="무시됨"), {"langgraph_node": "tools"})
        yield "messages", (AIMessageChunk(content="10일입니다."), {"langgraph_node": "model"})


class BrokenAgent:
    async def astream(self, *a, **kw):
        raise RuntimeError("boom")
        yield


class FakeRuntime:
    def __init__(self, agent):
        self.agent, self.tools, self.connected = agent, [], []


logged = []


def _events(monkeypatch, agent):
    logged.clear()
    monkeypatch.setattr(web, "runtime", FakeRuntime(agent))
    monkeypatch.setattr(web, "log_request", lambda **kw: logged.append(kw))  # 로그 파일에 안 씀
    client = TestClient(web.app)  # with 블록 없이 → lifespan(MCP 연결) 실행 안 함
    res = client.post("/api/chat", json={"message": "병가 며칠?", "thread_id": "t1"})
    assert res.status_code == 200
    return [json.loads(line) for line in res.text.splitlines() if line]


def test_chat_streams_tool_then_tokens_then_done(monkeypatch):
    events = _events(monkeypatch, FakeAgent())
    assert events[0] == {"type": "tool", "name": "search_documents", "args": {"query": "병가"}}
    assert "".join(e["text"] for e in events if e["type"] == "token") == "병가는 10일입니다."
    assert events[-2]["type"] == "usage" and {"cost_usd", "latency_s"} <= events[-2].keys()
    assert events[-1] == {"type": "done"}
    assert logged[0]["tools"] == ["search_documents"] and logged[0]["error"] is None


def test_chat_reports_error_and_still_finishes(monkeypatch):
    events = _events(monkeypatch, BrokenAgent())
    assert events[0]["type"] == "error" and "boom" in events[0]["text"]
    assert events[-1] == {"type": "done"}
    assert "boom" in logged[0]["error"]
