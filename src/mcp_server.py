"""사내 문서 검색(RAG)을 MCP 서버로 제공한다 (공식 mcp SDK 의 FastMCP 사용).

이 서버를 등록하면 Claude Desktop, Claude Code 같은 MCP 클라이언트에서도
"예시랩 문서 검색"을 도구로 쓸 수 있다.

  python src/mcp_server.py        # stdio 로 실행 (MCP 클라이언트가 띄워서 사용)

주의: stdio MCP 서버는 표준출력(stdout)이 통신 채널이라 print() 를 쓰면 안 된다.
"""
import sys
from pathlib import Path

# 어느 폴더에서 실행해도 `from src...` import 가 되도록 (MCP 클라이언트는 작업 폴더를 보장하지 않음)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402

from src import config  # noqa: E402
from src.retrieval import get_retriever  # noqa: E402

mcp = FastMCP("examplelab-docs")
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


@mcp.tool(annotations=READ_ONLY)
def list_documents() -> list[str]:
    """예시랩 사내 문서(규정, 가이드, 회의록) 파일 목록을 반환한다."""
    return sorted(p.name for p in config.DATA_DIR.iterdir()
                  if p.suffix.lower() in {".md", ".txt", ".pdf"} and p.name != "README.md")


@mcp.tool(annotations=READ_ONLY)
def search_documents(query: str, source: str | None = None, k: int = 4) -> list[dict]:
    """예시랩 사내 문서에서 query 와 의미가 가까운 내용을 찾는다.

    Args:
        query: 검색할 질문이나 키워드 (예: "병가 며칠", "PAY-E2107")
        source: 특정 파일 안에서만 찾을 때 파일명 (list_documents 결과 중 하나)
        k: 가져올 결과 수 (1~10)
    """
    docs = get_retriever().search(query, k=max(1, min(k, 10)), source=source,
                                  mode=config.RETRIEVAL_MODE)
    return [{"source": d.metadata.get("source"), "content": d.page_content} for d in docs]


if __name__ == "__main__":
    mcp.run()  # 기본 stdio
