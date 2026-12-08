# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Korean-language toy project: a work assistant chatbot built from Claude API (via LangChain), RAG over local documents (Chroma + local HuggingFace embeddings), and an agent that uses Jira/Slack through MCP servers. There is a FastAPI web chat UI. User-facing text, prompts, and code comments are in Korean. Keep it that way.

## Commands

Everything runs from the repo root with the project venv (`.venv`, Python 3.12). Modules import as `from src import ...`, so run them with `python -m src.<module>`, not `python src/<file>.py`.

```bash
source .venv/bin/activate
pip install -r requirements.txt

python -m src.ingest                  # rebuild vector DB from data/ (wipes .chroma/ first)
python -m src.db_stats [file.md]      # chunk counts per source / preview one source's chunks
python main.py                        # plain RAG chain, terminal
python -m src.agent [--confirm]       # agent in terminal; --confirm = y/N before write tools
python -m src.web                     # web chat at http://127.0.0.1:8000
```

There are no tests, linter, or build step. To check code without calling Claude, construct objects with a dummy key, e.g. `ANTHROPIC_API_KEY=dummy .venv/bin/python -c "from src.rag import build_chain; build_chain()"`. Use `ChatAnthropic._get_request_payload(...)` to inspect the exact API request. Real Jira/Slack credentials are in `.env`. Read-only checks are fine. Ask before doing anything that creates Jira issues or posts Slack messages, because creating an issue also posts to Slack automatically.

Slack needs Node (`npx`). Jira's MCP server runs through `uvx`, which comes from the `uv` pip package installed in `.venv`. `mcp_servers.py` locates it next to `sys.executable`.

## Architecture

**Shared LLM config.** `src/rag.py:get_llm()` is the single place where `ChatAnthropic` is configured. Both the RAG chain and the agent use it. It uses `claude-opus-5-5` with `effort="medium"` and server-side refusal fallback (`betas=["server-side-fallback-2026-07-01"]`, `model_kwargs={"fallbacks": "default"}`). This model rejects `temperature`/`top_p`/`top_k`, disabled thinking or `budget_tokens`, forced `tool_choice` (`any`/`tool`), and assistant prefill, all with 400 errors. Steer behavior with the prompt and `effort` instead.

**RAG pipeline.**
- `ingest.py` writes Documents with `metadata["source"]` set to the path relative to `DATA_DIR`, plus `page` for PDFs. It splits them into 800/100-character chunks and adds them to Chroma.
- `vectorstore.py` defines both the embedding model and the store. Ingest and query must use the same embedding model, so changing `EMBEDDING_MODEL` requires re-running ingest.
- The agent's `search_documents` tool filters by the `source` metadata. If you change how `source` is computed, that filter breaks.
- `data/` holds a fictional company's docs ("예시랩", see `data/README.md`, which ingest skips). The agent can scope a search to one file with `list_documents` + the `source` filter. This was added because a single large document once crowded out small ones in top-k.
- `langchain-community` is intentionally not used (it is being sunset). Loaders are hand-written with `pathlib` and `pypdf`.

**Agent runtime (`src/agent.py:AgentRuntime`).** An async context manager shared by the CLI and the web server.
- It opens one long-lived MCP session per server (`AsyncExitStack` + `client.session(name)`), so server processes are not respawned on every call. A server that fails to connect, for example from a bad token or missing scope, is skipped and the other servers still work.
- It builds the agent with `langchain.agents.create_agent` + `InMemorySaver`. Conversation memory is keyed by `thread_id` and is lost on restart.
- The system prompt is generated from the servers that actually connected.

**MCP wiring (`src/mcp_servers.py`).**
- `get_connections()` includes only the servers whose env vars are set.
- **To expose a new MCP tool to the agent, add it to `ALLOWED_TOOLS`.** Everything else a server offers is filtered out on purpose (mcp-atlassian exposes 60+ tools, including deletes).
- `WRITE_TOOLS` controls which tools get the `--confirm` prompt.
- Jira uses `sooperset/mcp-atlassian`. Its `JIRA_USERNAME` env var is filled from our `JIRA_EMAIL`.
- Slack uses `korotovsky/slack-mcp-server` (pinned `@1.3.0`). It validates the token and lists channels at startup, and it exits on `invalid_auth` or `missing_scope`. Posting works only to `SLACK_CHANNEL_ID`, because `SLACK_MCP_ADD_MESSAGE_TOOL` restricts it at the server level. The message tool takes `payload` + `content_type` (`text/markdown`), not `text`.

**Interceptors.** Side effects run as `langchain-mcp-adapters` tool interceptors `(request, handler)`, not as agent instructions.
- `notify_slack_on_issue`: after a successful `jira_create_issue`, the code posts to Slack itself. It pulls the issue key out of the result with a regex and appends a note to the tool result so the model knows the notification was sent. The system prompt tells the model not to post that notification again. Keep the two in sync.
- `confirm_writes`: used only with `--confirm`.

**Web (`src/web.py` + `src/static/index.html`).**
- The FastAPI lifespan holds one `AgentRuntime`.
- `POST /api/chat {message, thread_id}` streams NDJSON events: `token`, `tool`, `error`, `done`. They come from `agent.astream(stream_mode=["messages", "updates"])`. Tokens come only from the `model` node, and tool calls from `updates`. The browser-side parser in `index.html` depends on this event format.
- The server binds to `127.0.0.1` on purpose: it has no auth and the agent has Jira/Slack write access.
- `__main__` starts the server with `asyncio.run(uvicorn.Server(config).serve())`, not `uvicorn.run()`. PyCharm's debugger replaces `asyncio.run` with a version that has no `loop_factory` argument, and uvicorn ≥0.36 passes that argument, so `uvicorn.run()` crashes under the debugger. The file also adds the repo root to `sys.path` so it can be run directly as `python src/web.py`.

## Config

All settings come from `.env` through `src/config.py`. `.env.example` documents every key, including the Slack bot scopes the MCP server needs. Generated or local paths that are not committed: `.chroma/`, `.env`.
