"""검색기: 벡터 검색 / 키워드(BM25) 검색 / 둘을 합친 하이브리드 검색.

- 벡터 검색: 의미가 비슷한 문장을 찾는다 ("아파서 쉬면" ↔ "병가"). 정확한 코드/숫자에는 약하다.
- BM25: 단어가 겹치는 문장을 찾는다 ("PAY-E2107" 같은 에러 코드). 바꿔 말한 질문에는 약하다.
- 하이브리드: 두 결과를 RRF(Reciprocal Rank Fusion)로 합친다.
    점수(문서) = Σ 1 / (60 + 그 검색기에서의 순위)
  두 검색기에서 모두 상위권인 청크가 가장 위로 올라온다.
"""
import re
from functools import lru_cache

from kiwipiepy import Kiwi
from langchain_chroma import Chroma
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

# 의미를 가진 품사만 키워드로 사용 (명사, 동사/형용사 어간, 외국어, 숫자 등)
_KEEP_TAGS = ("NN", "VV", "VA", "XR", "SL", "SN", "SH")
_CODE = re.compile(r"[A-Za-z]+-[A-Za-z]*\d+")  # PAY-E2107, AUTH-E0502 같은 코드는 통째로 토큰화


@lru_cache(maxsize=1)
def _kiwi() -> Kiwi:
    return Kiwi()


def tokenize_ko(text: str) -> list[str]:
    tokens = [t.form.lower() for t in _kiwi().tokenize(text) if t.tag.startswith(_KEEP_TAGS)]
    tokens += [c.lower() for c in _CODE.findall(text)]
    return tokens


def _key(doc: Document) -> tuple:
    return (doc.metadata.get("source"), doc.page_content)


class HybridRetriever:
    def __init__(self, vectorstore: Chroma, docs: list[Document]):
        """docs: 벡터DB에 들어 있는 것과 같은 청크 목록 (BM25 인덱스용)."""
        self.vs = vectorstore
        self.docs = docs
        self.bm25 = BM25Okapi([tokenize_ko(d.page_content) for d in docs])

    @classmethod
    def from_vectorstore(cls, vectorstore: Chroma) -> "HybridRetriever":
        """이미 저장된 Chroma 에서 청크를 꺼내 BM25 인덱스를 만든다 (앱 시작 시 1회)."""
        data = vectorstore.get(include=["documents", "metadatas"])
        docs = [Document(page_content=t, metadata=m or {})
                for t, m in zip(data["documents"], data["metadatas"])]
        return cls(vectorstore, docs)

    def vector_search(self, query: str, k: int, source: str | None = None) -> list[Document]:
        kwargs = {"filter": {"source": source}} if source else {}
        return self.vs.similarity_search(query, k=k, **kwargs)

    def bm25_search(self, query: str, k: int, source: str | None = None) -> list[Document]:
        scores = self.bm25.get_scores(tokenize_ko(query))
        ranked = sorted(range(len(self.docs)), key=lambda i: scores[i], reverse=True)
        out = [self.docs[i] for i in ranked if scores[i] > 0
               and (source is None or self.docs[i].metadata.get("source") == source)]
        return out[:k]

    def hybrid_search(self, query: str, k: int, source: str | None = None,
                      candidates: int = 20, rrf_k: int = 60) -> list[Document]:
        fused: dict[tuple, float] = {}
        by_key: dict[tuple, Document] = {}
        for results in (self.vector_search(query, candidates, source),
                        self.bm25_search(query, candidates, source)):
            for rank, doc in enumerate(results, start=1):
                key = _key(doc)
                by_key[key] = doc
                fused[key] = fused.get(key, 0.0) + 1.0 / (rrf_k + rank)
        best = sorted(fused, key=fused.get, reverse=True)[:k]
        return [by_key[key] for key in best]

    def search(self, query: str, k: int = 4, source: str | None = None,
               mode: str = "hybrid") -> list[Document]:
        return {"vector": self.vector_search, "bm25": self.bm25_search,
                "hybrid": self.hybrid_search}[mode](query, k, source)


@lru_cache(maxsize=1)
def get_retriever() -> HybridRetriever:
    """앱용 검색기 (저장된 .chroma 기준, 프로세스당 1번 생성)."""
    from src.vectorstore import get_vectorstore
    return HybridRetriever.from_vectorstore(get_vectorstore())
