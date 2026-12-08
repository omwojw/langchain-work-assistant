import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "jhgan/ko-sroberta-multitask")
CHROMA_DIR = ROOT / os.getenv("CHROMA_DIR", ".chroma")
DATA_DIR = ROOT / os.getenv("DATA_DIR", "data")
COLLECTION = "docs"

# 청크 크기와 검색 방식 (eval/retrieval_eval.py 실험 결과로 정함)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "300"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "40"))
RETRIEVAL_MODE = os.getenv("RETRIEVAL_MODE", "vector")  # vector | bm25 | hybrid

JIRA_URL = os.getenv("JIRA_URL", "").rstrip("/")
JIRA_EMAIL = os.getenv("JIRA_EMAIL", "")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN", "")
JIRA_PROJECT_KEY = os.getenv("JIRA_PROJECT_KEY", "")

SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN", "")
SLACK_CHANNEL_ID = os.getenv("SLACK_CHANNEL_ID", "")

# 데모 모드: Jira/Slack MCP 서버 대신 메모리 속 가짜 Jira/Slack 을 쓴다 (src/demo.py).
# Claude API 키만 있으면 일감 생성 → 슬랙 알림 흐름을 볼 수 있다.
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() in ("1", "true", "yes")
if DEMO_MODE:
    JIRA_URL = "/demo"          # 웹 화면에서 /demo/browse/<키> 로 열림
    JIRA_PROJECT_KEY = "DEMO"
    SLACK_CHANNEL_ID = "C0DEMO"
