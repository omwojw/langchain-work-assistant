"""Jira 일감 생성 → Slack 자동 알림 interceptor (MCP 서버/Claude 없이 가짜 객체로 검증)."""
import asyncio
from dataclasses import dataclass

from mcp.types import CallToolResult, TextContent

from src import config
from src.agent import AgentRuntime


@dataclass
class FakeRequest:
    name: str
    args: dict
    server_name: str = "jira"


class FakeSlackTool:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    async def ainvoke(self, args):
        if self.fail:
            raise RuntimeError("not_in_channel")
        self.calls.append(args)


def _ok(text='{"issue": {"key": "LLM-7"}}'):
    async def handler(_req):
        return CallToolResult(content=[TextContent(type="text", text=text)])
    return handler


def _run(rt, req, handler):
    return asyncio.run(rt.notify_slack_on_issue(req, handler))


def test_posts_to_slack_after_issue_created(monkeypatch):
    monkeypatch.setattr(config, "SLACK_CHANNEL_ID", "C123")
    monkeypatch.setattr(config, "JIRA_URL", "https://example.atlassian.net")
    rt, slack = AgentRuntime(), FakeSlackTool()
    rt._slack_post = slack

    result = _run(rt, FakeRequest("jira_create_issue", {"summary": "세션 만료 수정", "issue_type": "버그"}), _ok())

    assert len(slack.calls) == 1
    msg = slack.calls[0]
    assert msg["channel_id"] == "C123"
    assert "LLM-7" in msg["payload"] and "세션 만료 수정" in msg["payload"]
    assert "https://example.atlassian.net/browse/LLM-7" in msg["payload"]
    # 모델이 알림 전송 사실을 알 수 있도록 결과에 메모가 붙는다 (중복 전송 방지)
    assert any("슬랙 채널에 알림을 보냈음" in c.text for c in result.content)


def test_no_slack_when_issue_creation_failed():
    rt, slack = AgentRuntime(), FakeSlackTool()
    rt._slack_post = slack

    async def failed(_req):
        return CallToolResult(content=[TextContent(type="text", text="error")], isError=True)

    result = _run(rt, FakeRequest("jira_create_issue", {"summary": "x"}), failed)
    assert result.isError and slack.calls == []


def test_other_tools_pass_through():
    rt, slack = AgentRuntime(), FakeSlackTool()
    rt._slack_post = slack
    _run(rt, FakeRequest("jira_search", {"jql": "x"}), _ok())
    assert slack.calls == []


def test_slack_failure_does_not_break_jira_result():
    rt = AgentRuntime()
    rt._slack_post = FakeSlackTool(fail=True)
    result = _run(rt, FakeRequest("jira_create_issue", {"summary": "x"}), _ok())
    assert not result.isError
    assert any("슬랙 알림 전송 실패" in c.text for c in result.content)
