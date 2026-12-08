"""웹 챗봇 서버 (FastAPI).

  python -m src.web   →  http://127.0.0.1:8000

POST /api/chat 으로 질문을 받으면 에이전트 실행 과정을 NDJSON(한 줄에 JSON 하나)으로 스트리밍:
  {"type": "tool",  "name": "...", "args": {...}}   도구 호출
  {"type": "token", "text": "..."}                  답변 글자 조각
  {"type": "usage", "input_tokens": .., "output_tokens": .., "cost_usd": .., "latency_s": ..}
  {"type": "error", "text": "..."} / {"type": "done"}
"""
import json
import logging
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

# `python src/web.py` 처럼 파일로 직접 실행해도 `from src...` import 가 되도록 프로젝트 루트를 경로에 추가
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI
from langchain_core.callbacks import get_usage_metadata_callback
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from src.agent import AgentRuntime
from src.usage import log_request, summarize

STATIC = Path(__file__).parent / "static"
log = logging.getLogger("uvicorn.error")
runtime: AgentRuntime | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 서버가 켜질 때 MCP 서버들에 한 번 연결해 두고, 꺼질 때 정리
    global runtime
    async with AgentRuntime(confirm=False) as rt:
        runtime = rt
        yield


app = FastAPI(lifespan=lifespan)


class ChatRequest(BaseModel):
    message: str
    thread_id: str  # 브라우저 탭(대화)마다 다른 값 → 대화 기억이 분리됨


def _line(obj) -> str:
    return json.dumps(obj, ensure_ascii=False) + "\n"


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/info")
def info():
    return {"tools": [t.name for t in runtime.tools], "servers": runtime.connected}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    cfg = {"configurable": {"thread_id": req.thread_id}}
    inputs = {"messages": [{"role": "user", "content": req.message}]}

    async def events():
        started, tools, error = time.time(), [], None
        with get_usage_metadata_callback() as usage:
            try:
                # messages: 답변 토큰 스트리밍 / updates: 완성된 도구 호출
                async for mode, data in runtime.agent.astream(
                        inputs, cfg, stream_mode=["messages", "updates"]):
                    if mode == "messages":
                        chunk, meta = data
                        if meta.get("langgraph_node") == "model" and chunk.text:
                            yield _line({"type": "token", "text": chunk.text})
                    else:
                        for node, upd in data.items():
                            for msg in (upd or {}).get("messages", []):
                                for call in getattr(msg, "tool_calls", None) or []:
                                    tools.append(call["name"])
                                    yield _line({"type": "tool", "name": call["name"],
                                                 "args": call["args"]})
            except Exception as e:
                log.exception("agent error")
                error = f"{type(e).__name__}: {e}"[:500]
                yield _line({"type": "error", "text": error})
        stats = summarize(usage.usage_metadata, started)
        log_request(thread_id=req.thread_id, question=req.message[:200], tools=tools,
                    error=error, **stats)
        yield _line({"type": "usage", **stats})
        yield _line({"type": "done"})

    return StreamingResponse(events(), media_type="application/x-ndjson")


if __name__ == "__main__":
    import asyncio

    import uvicorn

    # 에이전트가 Jira/Slack 쓰기 권한을 가지므로 내 컴퓨터(127.0.0.1)에서만 접속 허용
    config = uvicorn.Config(app, host="127.0.0.1", port=8000)
    # uvicorn.run() 은 asyncio.run(..., loop_factory=...) 를 호출하는데,
    # PyCharm 디버거가 바꿔치기한 asyncio.run 은 loop_factory 를 몰라서 TypeError 가 난다.
    # 그래서 서버를 직접 띄운다 (일반 실행/디버그 모드 둘 다 동작).
    asyncio.run(uvicorn.Server(config).serve())
