"""데모 모드용 가짜 Jira / Slack (메모리 저장, 서버 재시작 시 초기화).

실제 MCP 서버(mcp-atlassian, slack-mcp-server)의 도구와 **이름과 인자를 똑같이** 맞췄다.
그래서 에이전트 코드, 시스템 프롬프트, 호출 횟수 제한(ToolCallLimitMiddleware)이 실제와 동일하게 동작한다.
차이점: Jira 일감이 생성되면 실제 모드의 interceptor 대신 이 모듈이 직접 가짜 Slack 에 알림을 남긴다.
"""
import copy
import json
import re
import threading
import time

from langchain_core.tools import tool

from src import config
from src.notifications import issue_notification

CHANNELS = [
    {"id": "C0DEMO", "name": "#일반", "purpose": "공지와 팀 전체 대화"},
    {"id": "C0DEV", "name": "#개발", "purpose": "개발 논의"},
]
ISSUE_TYPES = ["작업", "버그", "스토리", "에픽"]

# 중복 확인을 보여 주기 위한 기존 일감 (data/meeting_notes_2026-11-30.md 의 액션 아이템 일부)
SEED_ISSUES = [
    {"summary": "보조 PG 자동 전환 기능 설계 문서 작성", "issue_type": "작업", "status": "진행 중",
     "description": "PG 연결 타임아웃이 1분간 10% 이상이면 보조 PG로 자동 전환. 근거: meeting_notes_2026-11-30.md"},
    {"summary": "PAY-E1001 알림 임계값 1분 단위 집계로 조정", "issue_type": "작업", "status": "완료",
     "description": "현재 5분 집계 → 1분 단위. 근거: meeting_notes_2026-11-30.md"},
]
SEED_MESSAGES = [
    {"channel_id": "C0DEMO", "user": "김예시", "text": "12/7 결제팀 주간 회의록 위키에 올렸습니다 🙏"},
]


class DemoWorkspace:
    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self.issues, self.messages, self._seq = [], [], 0
            for i in SEED_ISSUES:
                self._add_issue(**i, new=False)
            for m in SEED_MESSAGES:
                self.messages.append({**m, "ts": time.strftime("%H:%M"), "new": False})

    def _add_issue(self, summary, issue_type, description="", status="할 일", new=True):
        self._seq += 1
        issue = {"key": f"{config.JIRA_PROJECT_KEY or 'DEMO'}-{self._seq}", "summary": summary,
                 "issue_type": issue_type, "status": status, "description": description or "",
                 "created": time.strftime("%H:%M"), "new": new}
        self.issues.append(issue)
        return issue

    def create_issue(self, summary, issue_type, description=""):
        with self._lock:
            return copy.deepcopy(self._add_issue(summary, issue_type, description))

    def post_message(self, channel_id, text, user="업무 도우미(봇)"):
        with self._lock:
            self.messages.append({"channel_id": channel_id, "user": user, "text": text,
                                  "ts": time.strftime("%H:%M"), "new": True})

    def search(self, jql: str, limit: int = 10):
        # text ~ "..." / summary ~ "..." 의 검색어만 단순 부분 일치로 처리
        terms = [w for q in re.findall(r'~\s*"([^"]+)"', jql) for w in q.split() if len(w) >= 2]
        with self._lock:
            hits = [i for i in reversed(self.issues)
                    if not terms or any(t in i["summary"] + i["description"] for t in terms)]
            return copy.deepcopy(hits[:limit])

    def snapshot(self):
        with self._lock:
            return {"issues": copy.deepcopy(self.issues), "messages": copy.deepcopy(self.messages),
                    "channels": CHANNELS, "project_key": config.JIRA_PROJECT_KEY}


workspace = DemoWorkspace()


def build_tools() -> list:
    """실제 MCP 도구와 같은 이름/인자의 가짜 도구 목록."""

    @tool
    def jira_search(jql: str, fields: str | None = None, limit: int = 10) -> str:
        """JQL 로 Jira 일감을 검색한다. 예: project = DEMO AND text ~ "세션 만료" """
        issues = workspace.search(jql, limit)
        return json.dumps({"total": len(issues), "issues": [
            {"key": i["key"], "summary": i["summary"], "status": i["status"],
             "issue_type": i["issue_type"]} for i in issues]}, ensure_ascii=False)

    @tool
    def jira_get_issue(issue_key: str) -> str:
        """Jira 일감 상세를 조회한다."""
        issue = next((i for i in workspace.snapshot()["issues"] if i["key"] == issue_key), None)
        return json.dumps(issue or {"error": f"{issue_key} 없음"}, ensure_ascii=False)

    @tool
    def jira_get_project_issue_types(project_key: str) -> str:
        """프로젝트에서 쓸 수 있는 이슈 유형 목록을 조회한다."""
        return json.dumps([{"name": t} for t in ISSUE_TYPES], ensure_ascii=False)

    @tool
    def jira_create_issue(project_key: str, summary: str, issue_type: str,
                          assignee: str | None = None, description: str | None = None) -> str:
        """Jira 일감을 생성한다. issue_type 은 jira_get_project_issue_types 의 이름을 쓴다."""
        if issue_type not in ISSUE_TYPES:
            return json.dumps({"error": f"알 수 없는 이슈 유형: {issue_type}. 가능: {ISSUE_TYPES}"},
                              ensure_ascii=False)
        issue = workspace.create_issue(summary, issue_type, description or "")
        # 실제 모드의 notify_slack_on_issue interceptor 와 같은 동작
        workspace.post_message(config.SLACK_CHANNEL_ID, issue_notification(
            issue["key"], {"summary": summary, "issue_type": issue_type, "description": description}))
        return json.dumps({"message": "Issue created successfully",
                           "issue": {"key": issue["key"], "summary": summary}},
                          ensure_ascii=False) + "\n[자동] 슬랙 채널에 알림을 보냈음"

    @tool
    def channels_list(channel_types: str = "public_channel", limit: int = 100) -> str:
        """슬랙 채널 목록을 조회한다."""
        return "\n".join(["id,name,purpose"] + [f"{c['id']},{c['name']},{c['purpose']}" for c in CHANNELS])

    @tool
    def conversations_history(channel_id: str, limit: str = "1d") -> str:
        """슬랙 채널의 최근 메시지를 조회한다."""
        msgs = [m for m in workspace.snapshot()["messages"] if m["channel_id"] == channel_id]
        return "\n".join(f"[{m['ts']}] {m['user']}: {m['text']}" for m in msgs) or "메시지 없음"

    @tool
    def conversations_add_message(channel_id: str, payload: str, thread_ts: str | None = None,
                                  content_type: str = "text/markdown") -> str:
        """슬랙 채널에 메시지를 보낸다."""
        # 실제 서버의 SLACK_MCP_ADD_MESSAGE_TOOL 처럼 지정 채널만 허용
        if channel_id != config.SLACK_CHANNEL_ID:
            return f"error: {channel_id} 채널에는 메시지 전송이 허용되지 않음"
        workspace.post_message(channel_id, payload)
        return "ok"

    return [jira_search, jira_get_issue, jira_get_project_issue_types, jira_create_issue,
            channels_list, conversations_history, conversations_add_message]
