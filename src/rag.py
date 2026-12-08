"""Retriever + Claude 로 질문에 답하는 RAG 체인."""
from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough

from src import config
from src.vectorstore import get_vectorstore

PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "아래 <context>의 내용만 근거로 질문에 한국어로 답하세요. "
     "근거가 없으면 모른다고 답하고, 답변 끝에 참고한 출처 파일명을 적으세요.\n\n"
     "<context>\n{context}\n</context>"),
    ("human", "{question}"),
])


def get_llm() -> ChatAnthropic:
    return ChatAnthropic(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        effort="medium",  # low / medium / high / xhigh / max
        # 안전 분류기가 요청을 거절(refusal)하면 서버가 다른 모델로 자동 재시도
        betas=["server-side-fallback-2026-07-01"],
        model_kwargs={"fallbacks": "default"},
    )


def format_docs(docs) -> str:
    return "\n\n".join(
        f"[출처: {d.metadata.get('source', '?')}]\n{d.page_content}" for d in docs
    )


def build_chain(k: int = 4):
    retriever = get_vectorstore().as_retriever(search_kwargs={"k": k})
    return (
        {"context": retriever | format_docs, "question": RunnablePassthrough()}
        | PROMPT
        | get_llm()
        | StrOutputParser()
    )
