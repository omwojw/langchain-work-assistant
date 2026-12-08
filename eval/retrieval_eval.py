"""검색(Retrieval) 평가 — Claude 호출 없음, 비용 0.

질문마다 "정답 근거 문장(evidence)이 들어 있는 청크"가 검색 결과 몇 위에 나오는지 본다.
청크 크기 × 검색 방식 조합별로 지표를 비교한다.

  python -m eval.retrieval_eval
  python -m eval.retrieval_eval --show-misses   # 틀린 질문 목록도 출력

지표
- Hit@k : 정답 청크가 상위 k개 안에 있는 질문 비율 (앱은 k=4 사용)
- MRR   : 1/정답 순위 의 평균 (1위면 1.0, 2위면 0.5 …, 10위 밖이면 0)
"""
import json
import re
import sys
import uuid
from collections import defaultdict
from pathlib import Path

from langchain_chroma import Chroma

from src.ingest import load_documents, split_documents
from src.retrieval import HybridRetriever
from src.vectorstore import get_embeddings

HERE = Path(__file__).parent
CHUNK_SIZES = [300, 500, 800]
MODES = ["vector", "bm25", "hybrid"]
K_MAX = 10


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def load_dataset():
    rows = [json.loads(l) for l in (HERE / "dataset.jsonl").read_text().splitlines() if l.strip()]
    # 정답 근거가 실제 문서에 있는지 먼저 검증 (데이터셋 오타 방지)
    texts = {d.metadata["source"]: norm(d.page_content) for d in load_documents()}
    for r in rows:
        assert norm(r["evidence"]) in texts[r["source"]], f"evidence not found: #{r['id']}"
    return rows


def rank_of_answer(results, row) -> int | None:
    ev = norm(row["evidence"])
    for i, d in enumerate(results, start=1):
        if d.metadata.get("source") == row["source"] and ev in norm(d.page_content):
            return i
    return None


def main():
    rows = load_dataset()
    docs = load_documents()
    emb = get_embeddings()
    show_misses = "--show-misses" in sys.argv

    table = []
    for size in CHUNK_SIZES:
        chunks = split_documents(docs, chunk_size=size, chunk_overlap=size // 8)
        # 실험용 인메모리 벡터DB (앱의 .chroma 는 건드리지 않음)
        vs = Chroma(collection_name=f"eval-{uuid.uuid4().hex[:8]}", embedding_function=emb)
        vs.add_documents(chunks)
        retriever = HybridRetriever(vs, chunks)

        for mode in MODES:
            ranks, by_type, misses = [], defaultdict(list), []
            for r in rows:
                rank = rank_of_answer(retriever.search(r["question"], k=K_MAX, mode=mode), r)
                ranks.append(rank)
                by_type[r["type"]].append(rank is not None and rank <= 4)
                if rank is None or rank > 4:
                    misses.append((r["id"], r["question"], rank))
            n = len(rows)
            hit = lambda k: sum(1 for x in ranks if x and x <= k) / n
            mrr = sum(1 / x for x in ranks if x) / n
            table.append({"chunk": size, "n_chunks": len(chunks), "mode": mode,
                          "hit1": hit(1), "hit3": hit(3), "hit4": hit(4), "mrr": mrr,
                          "by_type": {t: sum(v) / len(v) for t, v in by_type.items()},
                          "misses": misses})

    types = sorted({r["type"] for r in rows})
    lines = [f"# 검색 평가 결과 (질문 {len(rows)}개)", "",
             "| 청크 크기 | 청크 수 | 검색 방식 | Hit@1 | Hit@3 | Hit@4 | MRR | "
             + " | ".join(f"Hit@4 {t}" for t in types) + " |",
             "|---" * (7 + len(types)) + "|"]
    for t in table:
        lines.append(f"| {t['chunk']} | {t['n_chunks']} | {t['mode']} | {t['hit1']:.2f} | {t['hit3']:.2f} "
                     f"| {t['hit4']:.2f} | {t['mrr']:.3f} | "
                     + " | ".join(f"{t['by_type'].get(x, 0):.2f}" for x in types) + " |")
    report = "\n".join(lines)
    print(report)
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "retrieval.md").write_text(report + "\n", encoding="utf-8")

    if show_misses:
        for t in table:
            print(f"\n[{t['chunk']} / {t['mode']}] Top-4 밖 {len(t['misses'])}개")
            for i, q, rank in t["misses"]:
                print(f"  #{i} (순위 {rank or '10위 밖'}) {q}")


if __name__ == "__main__":
    main()
