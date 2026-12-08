"""공용 fixture. 실제 임베딩 모델/Claude/MCP 서버 없이 돌아가도록 가짜 객체를 쓴다."""
import os
import uuid

import pytest
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import DeterministicFakeEmbedding

os.environ.setdefault("ANTHROPIC_API_KEY", "test-dummy")  # ChatAnthropic 생성용 (호출은 안 함)


@pytest.fixture
def chunks():
    return [
        Document(page_content="병가는 연 10일까지 유급으로 사용할 수 있다.", metadata={"source": "leave.md"}),
        Document(page_content="배우자 출산 경조휴가는 10일이다.", metadata={"source": "leave.md"}),
        Document(page_content="PAY-E2107 은 카드사 승인 거절 급증을 뜻한다.", metadata={"source": "runbook.md"}),
        Document(page_content="온콜 수당은 주당 20만 원이다.", metadata={"source": "runbook.md"}),
        Document(page_content="국내 출장 일비는 1일 3만 원이다.", metadata={"source": "expense.md"}),
    ]


@pytest.fixture
def vectorstore(chunks):
    vs = Chroma(collection_name=f"test-{uuid.uuid4().hex[:8]}",
                embedding_function=DeterministicFakeEmbedding(size=64))
    vs.add_documents(chunks)
    return vs
