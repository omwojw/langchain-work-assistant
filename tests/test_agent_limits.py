"""ToolCallLimitMiddleware 로 쓰기 작업 횟수가 코드 단에서 제한되는지 검증 (가짜 모델, API 호출 없음)."""
from langchain.agents import create_agent
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from src.agent import RUN_LIMITS, build_middleware

created = []


@tool
def jira_create_issue(summary: str) -> str:
    """가짜 Jira 일감 생성."""
    created.append(summary)
    return f"created {summary}"


class ToolCallingFake(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_jira_create_is_capped_per_run():
    created.clear()
    n = RUN_LIMITS["jira_create_issue"] + 5  # 한도보다 많이 만들라고 "속은" 모델
    calls = [{"name": "jira_create_issue", "args": {"summary": f"일감{i}"}, "id": f"c{i}"} for i in range(n)]
    model = ToolCallingFake(messages=iter([AIMessage(content="", tool_calls=calls),
                                           AIMessage(content="끝")]))
    agent = create_agent(model=model, tools=[jira_create_issue], middleware=build_middleware())

    out = agent.invoke({"messages": [{"role": "user", "content": "일감 만들어"}]})

    assert len(created) == RUN_LIMITS["jira_create_issue"]
    blocked = [m for m in out["messages"] if isinstance(m, ToolMessage) and m.status == "error"]
    assert len(blocked) == 5
