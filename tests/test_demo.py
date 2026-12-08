"""데모 모드: 가짜 Jira/Slack 도구와 웹 API (Claude 호출 없음)."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from src import config, demo


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "JIRA_PROJECT_KEY", "DEMO")
    monkeypatch.setattr(config, "JIRA_URL", "/demo")
    monkeypatch.setattr(config, "SLACK_CHANNEL_ID", "C0DEMO")
    demo.workspace.reset()
    yield
    demo.workspace.reset()


def _tools():
    return {t.name: t for t in demo.build_tools()}


def test_demo_tools_match_real_mcp_tool_names():
    # 실제 모드에서 에이전트에 노출하는 도구와 이름이 같아야 프롬프트/미들웨어가 그대로 동작한다
    from src.mcp_servers import ALLOWED_TOOLS
    assert set(_tools()) == ALLOWED_TOOLS["jira"] | ALLOWED_TOOLS["slack"]


def test_create_issue_posts_slack_notification(demo_on):
    out = _tools()["jira_create_issue"].invoke(
        {"project_key": "DEMO", "summary": "세션 만료 500 에러 수정", "issue_type": "버그"})
    assert '"key": "DEMO-3"' in out and "[자동] 슬랙 채널에 알림을 보냈음" in out
    snap = demo.workspace.snapshot()
    assert snap["issues"][-1]["summary"] == "세션 만료 500 에러 수정"
    last = snap["messages"][-1]
    assert last["channel_id"] == "C0DEMO" and "DEMO-3" in last["text"] and "/demo/browse/DEMO-3" in last["text"]


def test_unknown_issue_type_is_rejected(demo_on):
    out = _tools()["jira_create_issue"].invoke({"project_key": "DEMO", "summary": "x", "issue_type": "Task"})
    assert "알 수 없는 이슈 유형" in out
    assert len(demo.workspace.snapshot()["issues"]) == 2  # 시드 2개 그대로


def test_search_finds_seeded_issue_for_duplicate_check(demo_on):
    out = json.loads(_tools()["jira_search"].invoke({"jql": 'project = DEMO AND text ~ "보조 PG"'}))
    assert out["total"] == 1 and out["issues"][0]["key"] == "DEMO-1"


def test_slack_post_only_to_allowed_channel(demo_on):
    t = _tools()["conversations_add_message"]
    assert t.invoke({"channel_id": "C0DEV", "payload": "hi"}).startswith("error")
    assert t.invoke({"channel_id": "C0DEMO", "payload": "hi"}) == "ok"


def test_runtime_uses_demo_tools_without_mcp(demo_on):
    from src.agent import AgentRuntime

    async def run():
        async with AgentRuntime() as rt:
            return rt.connected, {t.name for t in rt.tools}, rt.system_prompt()

    connected, names, prompt = asyncio.run(run())
    assert connected == ["jira", "slack"]
    assert {"search_documents", "jira_create_issue", "conversations_add_message"} <= names
    assert "DEMO" in prompt and "C0DEMO" in prompt


def test_demo_api(demo_on, monkeypatch):
    import src.web as web
    client = TestClient(web.app)  # lifespan 없이
    assert client.get("/api/demo/state").json()["project_key"] == "DEMO"
    assert "보조 PG" in client.get("/demo/browse/DEMO-1").text
    assert client.get("/demo/browse/DEMO-999").status_code == 404
    assert client.post("/api/demo/reset").json() == {"ok": True}


def test_demo_api_hidden_when_not_demo(monkeypatch):
    import src.web as web
    monkeypatch.setattr(config, "DEMO_MODE", False)
    assert TestClient(web.app).get("/api/demo/state").status_code == 404
