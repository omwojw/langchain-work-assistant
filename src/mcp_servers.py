"""에이전트가 연결할 MCP 서버 설정.

MCP 서버 = 외부 서비스(Jira, Slack...)의 기능을 "AI가 쓸 수 있는 도구" 형태로
표준화해서 제공하는 별도 프로그램. 여기서는 stdio 방식이라
에이전트가 서버 프로세스를 직접 띄우고 표준입출력으로 대화한다.
"""
import os
import sys
from pathlib import Path

from src import config

# 에이전트에게 노출할 도구만 골라냄 (mcp-atlassian 은 도구가 60개가 넘음)
ALLOWED_TOOLS = {
    "jira": {"jira_search", "jira_get_issue", "jira_create_issue", "jira_get_project_issue_types"},
    "slack": {"channels_list", "conversations_history", "conversations_add_message"},
}

# 실제로 외부에 쓰기 작업을 하는 도구 → 실행 전에 사용자 확인
WRITE_TOOLS = {"jira_create_issue", "conversations_add_message"}


def get_connections() -> dict:
    """.env 에 설정이 있는 서버만 연결."""
    base_env = {"PATH": os.environ.get("PATH", "")}
    conns = {}

    if config.JIRA_URL and config.JIRA_API_TOKEN:
        conns["jira"] = {
            "transport": "stdio",
            "command": str(Path(sys.executable).parent / "uvx"),  # .venv 안의 uvx
            "args": ["mcp-atlassian"],
            "env": {
                **base_env,
                "JIRA_URL": config.JIRA_URL,
                "JIRA_USERNAME": config.JIRA_EMAIL,
                "JIRA_API_TOKEN": config.JIRA_API_TOKEN,
                "TOOLSETS": "all",
            },
        }

    if config.SLACK_BOT_TOKEN:
        # korotovsky/slack-mcp-server (Go 바이너리를 npm 으로 배포, 활발히 유지보수 중)
        conns["slack"] = {
            "transport": "stdio",
            "command": "npx",
            "args": ["-y", "slack-mcp-server@1.3.0", "--transport", "stdio"],
            "env": {
                **base_env,
                "SLACK_MCP_XOXB_TOKEN": config.SLACK_BOT_TOKEN,
                # 메시지 전송 도구는 기본 꺼짐 → 지정한 채널에만 허용 (서버 단 안전장치)
                "SLACK_MCP_ADD_MESSAGE_TOOL": config.SLACK_CHANNEL_ID or "",
                "SLACK_MCP_LOG_LEVEL": "warn",
            },
        }

    return conns
