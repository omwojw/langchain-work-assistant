"""Jira 일감 생성 알림 메시지 (실제 Slack MCP 와 데모 모드가 같은 형식을 쓰도록 분리)."""
from src import config


def issue_notification(key: str, args: dict) -> str:
    # content_type=text/markdown → Slack MCP 서버가 슬랙 형식으로 변환
    lines = [f"🎫 **Jira 일감 생성** [{key}]({config.JIRA_URL}/browse/{key})",
             f"**{args.get('summary', '')}**  ·  {args.get('issue_type', '')}"]
    if args.get("description"):
        lines.append(str(args["description"])[:500])
    return "\n".join(lines)
