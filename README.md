# 업무 도우미: LangChain + RAG + Claude + MCP 토이 프로젝트

사내 문서를 근거로 답하고, Jira 일감을 만들고, Slack에 알림을 보내는 **AI 에이전트 챗봇**입니다.

- **LLM**: Claude API (`claude-opus-5-5`)
- **RAG**: 문서 → 청크 분할 → 로컬 임베딩 → Chroma 벡터DB → 검색 결과를 프롬프트에 주입
- **LangChain**: 위 과정을 조립하는 프레임워크 (체인, 에이전트, 도구)
- **MCP**: Jira / Slack 기능을 표준 도구 형태로 연결
- **웹**: FastAPI + 채팅 화면 (토큰 스트리밍)

```
                         ┌──────────────────────── 브라우저 (http://127.0.0.1:8000) ───┐
                         │  채팅 화면  ── POST /api/chat ──▶  FastAPI (src/web.py)       │
                         └────────────────────────────────────────┬──────────────────────┘
                                                                  ▼
                                              ┌──── LangChain 에이전트 (src/agent.py) ────┐
                                              │  Claude 가 상황을 보고 도구를 골라 호출    │
                                              └───┬──────────────┬──────────────┬─────────┘
                                                  ▼              ▼              ▼
                                   로컬 도구 (RAG)        Jira MCP 서버     Slack MCP 서버
                                   list_documents         jira_search       channels_list
                                   search_documents       jira_create_issue conversations_add_message
                                        │                      │                 ▲
                                        ▼                      └─ 생성 성공 시 ──┘ 자동 알림
                                   Chroma 벡터DB (.chroma/)
                                        ▲
              data/*.md|txt|pdf ── ingest (분할 → 임베딩 → 저장)
```

---

## 주요 기능

| 기능 | 예시 질문 |
|---|---|
| 문서 기반 Q&A (RAG) | "병가는 며칠까지 유급이야?" → `hr_leave_policy.md` 근거로 답변 + 출처 표시 |
| Jira 조회 | "LLM 프로젝트 최근 이슈 보여줘" |
| Jira 일감 생성 | "회의록 액션아이템을 지라 일감으로 만들어줘" → 중복 확인 후 생성 |
| Slack 자동 알림 | 일감이 생성되면 지정 채널에 `🎫 Jira 일감 생성 LLM-3 …` 자동 전송 |
| Slack 메시지 | "슬랙에 오늘 회의 요약 보내줘" |
| 대화 기억 | 같은 대화 안에서 "방금 말한 첫 번째 거 담당이 누구야?" |

---

## 사전 준비

| 항목 | 용도 | 비고 |
|---|---|---|
| Python 3.12 | 전체 | 프로젝트의 `.venv` 사용 |
| Node.js 18+ (`npx`) | Slack MCP 서버 실행 | `node -v` 로 확인 |
| Anthropic API 키 | Claude 호출 | [console.anthropic.com](https://console.anthropic.com) → API Keys (결제수단/크레딧 필요, claude.ai 구독과 별개) |
| Jira API 토큰 | Jira MCP | 선택. 없으면 Jira 기능만 빠짐 |
| Slack 봇 토큰 | Slack MCP | 선택. 없으면 Slack 기능만 빠짐 |

Jira MCP 서버(`mcp-atlassian`)는 `requirements.txt`에 포함된 `uv`의 `uvx`로 자동 실행되므로 따로 설치할 필요가 없습니다.

---

## 설치

```bash
python3 -m venv .venv            # 이미 있으면 생략
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # 아래 "환경 변수" 참고해서 채우기
```

> 첫 실행 시 임베딩 모델(`jhgan/ko-sroberta-multitask`, 약 400MB)이 자동 다운로드됩니다.

---

## 환경 변수 (`.env`)

`.env`는 `.gitignore`에 포함되어 커밋되지 않습니다. 토큰이 설정된 서비스만 연결되고, 나머지는 건너뜁니다.

### Claude (필수)
```
ANTHROPIC_API_KEY=sk-ant-...
```

### Jira (선택)
1. https://id.atlassian.com/manage-profile/security/api-tokens → **API 토큰 만들기** (범위 없는 일반 토큰) → 복사
2. `.env`에 입력
```
JIRA_URL=https://회사명.atlassian.net
JIRA_EMAIL=Jira 로그인 이메일
JIRA_API_TOKEN=발급받은 토큰
JIRA_PROJECT_KEY=TOY            # 일감 번호 앞부분 (TOY-123 → TOY)
```

### Slack (선택)
1. https://api.slack.com/apps → **Create New App** → From scratch
2. **OAuth & Permissions** → Bot Token Scopes 추가
   `chat:write` `channels:read` `channels:history` `groups:read` `im:read` `mpim:read` `users:read`
3. **Install to Workspace** → **Bot User OAuth Token**(`xoxb-…`) 복사
4. 알림 받을 채널에서 `/invite @앱이름` ← **꼭 해야 메시지 전송 가능**
5. 채널 ID 확인: 채널 이름 클릭 → 맨 아래 `C…`
```
SLACK_BOT_TOKEN=xoxb-...
SLACK_CHANNEL_ID=C0123456789    # 이 채널로만 전송 허용됨
```

### 기타 (기본값 있음)
```
CLAUDE_MODEL=claude-opus-5-5
EMBEDDING_MODEL=jhgan/ko-sroberta-multitask
CHROMA_DIR=.chroma
DATA_DIR=data
```

---

## 실행

```bash
# 1) 문서 인덱싱: data/ 의 md, txt, pdf → 벡터DB  (문서를 추가/수정할 때마다 다시 실행)
python -m src.ingest

# 2-a) 웹 챗봇  → http://127.0.0.1:8000
python -m src.web

# 2-b) 터미널 에이전트 (Jira/Slack 포함)
python -m src.agent
python -m src.agent --confirm    # Jira 생성/Slack 전송 전에 y/N 확인

# 2-c) 단순 RAG Q&A (에이전트 없이 검색 → 답변만)
python main.py
```

### 벡터DB 내용 확인
```bash
python -m src.db_stats                    # 파일별 청크 수
python -m src.db_stats meeting_notes.md   # 특정 파일의 청크 미리보기
```
DB 툴(DBeaver, PyCharm Database 등)에서 `.chroma/chroma.sqlite3`를 **SQLite**로 열어 볼 수도 있습니다.
```sql
SELECT e.id,
  MAX(CASE WHEN m.key='source' THEN m.string_value END)          AS source,
  MAX(CASE WHEN m.key='page'   THEN m.int_value END)             AS page,
  MAX(CASE WHEN m.key='chroma:document' THEN m.string_value END) AS document
FROM embeddings e JOIN embedding_metadata m ON m.id = e.id
GROUP BY e.id ORDER BY source, page;
```
> SQLite에는 본문과 메타데이터만 있고, 벡터 자체는 옆의 UUID 폴더에 바이너리로 저장됩니다. 조회만 하고 수정하지 마세요.

---

## 프로젝트 구조

```
.
├── main.py                 # 단순 RAG 터미널 챗
├── data/                   # 검색 대상 문서 (가상 회사 "예시랩" 샘플, md/txt/pdf 지원)
├── src/
│   ├── config.py           # .env 로딩, 경로/설정값
│   ├── vectorstore.py      # 임베딩 모델 + Chroma 연결
│   ├── ingest.py           # 문서 로드 → 청크 분할 → 벡터DB 저장
│   ├── db_stats.py         # 벡터DB 내용 확인
│   ├── rag.py              # Claude 설정(get_llm) + RAG 체인
│   ├── mcp_servers.py      # MCP 서버 실행 설정, 노출할 도구 목록
│   ├── agent.py            # AgentRuntime: MCP 연결 + 에이전트 생성, Slack 자동 알림
│   ├── web.py              # FastAPI 서버 (/api/chat 스트리밍)
│   └── static/index.html   # 채팅 화면
├── .env.example
└── requirements.txt
```

---

## 동작 원리

### 1. RAG (Retrieval-Augmented Generation)
Claude는 우리 회사 문서를 모릅니다. 그래서 질문할 때마다 **관련 문서를 찾아서 프롬프트에 붙여** 보냅니다. 학습을 시키는 게 아니라 오픈북 시험 방식입니다.

**인덱싱** (`src/ingest.py`, 문서가 바뀔 때만)
1. **로드**: md/txt는 파일 단위, PDF는 페이지 단위로 `Document(본문 + 출처 메타데이터)` 생성
2. **청크 분할**: `RecursiveCharacterTextSplitter`로 800자씩, 앞뒤 100자 겹침
3. **임베딩**: 각 청크를 의미를 담은 768차원 벡터로 변환 (로컬 모델, 무료)
4. **저장**: 벡터 + 원문 + 메타데이터를 Chroma(`.chroma/`)에 저장

**질의** (질문할 때마다)
1. 질문도 같은 모델로 벡터화
2. Chroma에서 가장 가까운 청크 top-4 검색 (글자가 아니라 의미로 찾음)
3. 시스템 프롬프트의 `<context>`에 넣고 "이 내용만 근거로 답하라"고 지시
4. Claude가 답변 생성 → 스트리밍 출력

### 2. LangChain이 맡는 부분
| 단계 | LangChain 부품 |
|---|---|
| 문서/분할 | `Document`, `RecursiveCharacterTextSplitter` |
| 임베딩/벡터DB | `HuggingFaceEmbeddings`, `Chroma`, `.as_retriever()` |
| 프롬프트/LLM | `ChatPromptTemplate`, `ChatAnthropic`, `StrOutputParser` |
| 체인 조립 | LCEL 파이프 `retriever \| prompt \| llm \| parser` (`src/rag.py`) |
| 에이전트 | `create_agent`, `@tool`, `InMemorySaver`(대화 기억) |
| MCP 연결 | `langchain-mcp-adapters` (`MultiServerMCPClient`, `load_mcp_tools`) |

부품 인터페이스가 통일되어 있어서 Chroma를 다른 벡터DB로, Claude를 다른 모델로 바꿀 때 한두 줄만 고치면 됩니다.

### 3. 체인 vs 에이전트
- **체인** (`main.py`): 검색 → 답변. **정해진 순서**대로만 실행
- **에이전트** (`src/agent.py`, `src/web.py`): Claude가 **스스로 판단**해서 도구를 골라 여러 번 호출
```
"회의록 액션아이템을 지라 일감으로 만들어줘"
  🔧 list_documents()                         어떤 문서가 있나
  🔧 search_documents("액션 아이템", source="meeting_notes.md")
  🔧 jira_get_project_issue_types()            이슈 유형 이름 확인 (작업/버그…)
  🔧 jira_search(...)                          중복 확인
  🔧 jira_create_issue(...) × 3                생성
     └─ 📣 생성 성공할 때마다 Slack 자동 알림 (코드에서 실행)
  "LLM-3, LLM-4, LLM-5 를 생성했습니다…"
```
도구는 `@tool`이 붙은 파이썬 함수나 MCP 서버가 제공하는 함수이고, Claude는 **docstring(설명)** 을 읽고 언제 쓸지 판단합니다.

### 4. MCP (Model Context Protocol)
외부 서비스의 기능을 **AI가 쓸 수 있는 도구 형태로 표준화해서 제공하는 별도 프로그램**입니다. API 호출 코드를 직접 짜는 대신, 남이 만든 MCP 서버를 띄우고 도구를 받아 씁니다.

| 서버 | 실행 방식 | 이 프로젝트에서 쓰는 도구 |
|---|---|---|
| [sooperset/mcp-atlassian](https://github.com/sooperset/mcp-atlassian) | `uvx mcp-atlassian` (stdio) | `jira_search`, `jira_get_issue`, `jira_create_issue`, `jira_get_project_issue_types` |
| [korotovsky/slack-mcp-server](https://github.com/korotovsky/slack-mcp-server) | `npx slack-mcp-server@1.3.0` (stdio) | `channels_list`, `conversations_history`, `conversations_add_message` |

- 서버가 제공하는 도구 중 **필요한 것만** 에이전트에 노출합니다. mcp-atlassian은 도구가 60개 이상이고 삭제 같은 위험한 것도 있습니다. 목록은 `src/mcp_servers.py`의 `ALLOWED_TOOLS`에 있습니다.
- 앱이 시작할 때 서버마다 세션을 한 번 열고 재사용합니다.
- 연결에 실패한 서버(토큰 오류 등)는 건너뛰고 나머지로 동작합니다.

### 5. Jira 생성 → Slack 자동 알림
"슬랙에도 보내"를 Claude에게 맡기면 빠뜨릴 수 있어서, **MCP interceptor**(도구 호출을 가로채는 훅)로 코드에서 처리합니다 (`AgentRuntime.notify_slack_on_issue`).
- `jira_create_issue`가 성공하면 → 결과에서 일감 키를 추출 → `SLACK_CHANNEL_ID`로 메시지 전송
- 생성이 실패하면 알림을 보내지 않습니다
- Claude에게는 "알림 전송됨"을 알려 줘서 중복 전송을 막습니다

---

## 안전장치

- **웹 서버는 `127.0.0.1`에서만** 열립니다. 로그인이 없고 에이전트가 Jira/Slack 쓰기 권한을 가지므로 외부에 공개하지 마세요.
- **Slack 전송은 `SLACK_CHANNEL_ID` 채널로만** 가능합니다. Slack MCP 서버의 `SLACK_MCP_ADD_MESSAGE_TOOL` 설정으로 서버 단에서 막혀 있습니다.
- **노출 도구는 화이트리스트로** 관리합니다 (`ALLOWED_TOOLS`).
- **사람 확인이 필요하면** `python -m src.agent --confirm`으로 실행하세요. 쓰기 작업 전에 y/N을 묻습니다.
- **토큰은 `.env`에만** 넣으세요. 토큰은 내 계정 권한을 그대로 가집니다.

---

## 문제 해결

| 증상 | 원인 / 해결 |
|---|---|
| 회의록 같은 작은 문서가 검색이 안 됨 | 큰 PDF 청크에 묻힌 것. 에이전트는 `source` 필터로 파일을 지정해 검색합니다. `python -m src.db_stats`로 청크 분포를 확인하세요 |
| 문서를 추가했는데 답변에 반영 안 됨 | `python -m src.ingest`를 다시 실행하세요 |
| `slack 연결 실패` + 로그에 `missing_scope` | 봇 scope 부족. `groups:read`, `mpim:read` 등을 추가하고 **Reinstall to Workspace** 하세요 |
| `slack 연결 실패` + `invalid_auth` | `SLACK_BOT_TOKEN`이 틀림 |
| Slack 알림만 실패 (`not_in_channel`) | 채널에서 `/invite @앱이름` |
| Jira `401` | `JIRA_EMAIL` / `JIRA_API_TOKEN` 불일치 |
| Jira `404` | `JIRA_URL` 또는 `JIRA_PROJECT_KEY` 오타 |
| Jira 이슈 유형 오류 | 한글 Jira는 `Task` 대신 `작업`. 에이전트가 `jira_get_project_issue_types`로 확인하도록 되어 있습니다 |
| `langchain-community` deprecated 경고 | 이 프로젝트는 사용하지 않습니다. 설치되어 있다면 `pip uninstall langchain-community` |

---

## 더 해볼 만한 것

- 검색 품질 개선: 하이브리드 검색(키워드 + 벡터), 리랭커, 청크 크기 튜닝
- 문서 업로드 기능 (웹에서 파일 추가 → 자동 인덱싱)
- 대화 기억 영속화 (`InMemorySaver` → SQLite/Postgres 체크포인터)
- Confluence 연동 (mcp-atlassian에 Confluence 도구도 있음)
- 웹 화면에서 쓰기 작업 승인 버튼 (LangChain `HumanInTheLoopMiddleware`)
