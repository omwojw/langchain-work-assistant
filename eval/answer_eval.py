"""답변(Generation) 평가 — Claude 를 호출하므로 비용이 든다.

질문마다 RAG 체인으로 답변을 만든 뒤, 채점 모델(LLM-as-a-judge)이 정답(reference)과 비교해
correct / partial / incorrect 로 채점한다. 설정(청크 크기 × 검색 방식)별로 비교할 수 있다.

  python -m eval.answer_eval --n 3                             # 3문항만 시험 실행
  python -m eval.answer_eval --configs 300:vector,800:vector    # 설정 비교
  python -m eval.answer_eval --budget 2.5                       # 누적 비용이 $2.5 에 닿으면 중단

비용은 API 응답의 실제 토큰 수로 계산한다 (src/usage.py 의 가격표).

결과: eval/results/answer_<설정>.jsonl (문항별 답변/채점), eval/results/answer.md (요약)
"""
import argparse
import json
import time
import uuid
from pathlib import Path
from typing import Literal

from langchain_chroma import Chroma
from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from pydantic import BaseModel, Field

from eval.retrieval_eval import load_dataset
from src.ingest import load_documents, split_documents
from src.rag import PROMPT, format_docs, get_llm
from src.retrieval import HybridRetriever
from src.usage import cost_of
from src.vectorstore import get_embeddings

HERE = Path(__file__).parent
SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0}
DEFAULT_JUDGE = "claude-haiku-5-5"  # 채점은 모범 답안과 비교만 하면 돼서 저렴한 모델 사용


def pick(rows, n: int):
    """앞에서 n개가 아니라 전체에서 고르게 n개 (문서 종류가 치우치지 않도록)."""
    if not n or n >= len(rows):
        return rows
    step = len(rows) / n
    return [rows[int(i * step)] for i in range(n)]


class Verdict(BaseModel):
    reason: str = Field(description="판단 근거 (한두 문장)")
    verdict: Literal["correct", "partial", "incorrect"]


JUDGE_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "너는 사내 문서 Q&A 챗봇의 답변을 채점하는 평가자다.\n"
     "- correct: 정답의 핵심 사실(숫자, 기한, 조건)을 모두 맞게 포함한다. 표현이 달라도 된다.\n"
     "- partial: 핵심 사실 일부만 맞거나, 맞는 내용과 틀린 내용이 섞여 있다.\n"
     "- incorrect: 핵심 사실이 틀렸거나, 모른다고 답했거나, 질문과 무관하다.\n"
     "정답에 없는 추가 정보는 사실과 충돌하지 않으면 감점하지 않는다."),
    ("human", "질문: {question}\n\n정답: {answer}\n\n챗봇 답변:\n{prediction}"),
])


def build_chain(chunks, mode: str, k: int = 4):
    vs = Chroma(collection_name=f"ans-{uuid.uuid4().hex[:8]}", embedding_function=get_embeddings())
    vs.add_documents(chunks)
    retriever = HybridRetriever(vs, chunks)
    retrieve = RunnableLambda(lambda q: retriever.search(q, k=k, mode=mode))
    return ({"context": retrieve | format_docs, "question": RunnablePassthrough()}
            | PROMPT | get_llm() | StrOutputParser())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="300:vector", help="청크크기:검색방식, 쉼표로 여러 개")
    ap.add_argument("--n", type=int, default=0, help="전체에서 고르게 N문항만 (0=전체)")
    ap.add_argument("--judge-model", default=DEFAULT_JUDGE, help="채점 모델")
    ap.add_argument("--budget", type=float, default=3.0, help="누적 비용 상한($). 넘기 전에 중단")
    args = ap.parse_args()

    rows = pick(load_dataset(), args.n)
    docs = load_documents()
    judge_llm = get_llm(model=args.judge_model, effort="low")
    judge = JUDGE_PROMPT | judge_llm.with_structured_output(Verdict, method="json_schema")

    spent, done_q, stopped = 0.0, 0, False
    summary = []
    for cfg in args.configs.split(","):
        size, mode = cfg.split(":")
        chain = build_chain(split_documents(docs, int(size), int(size) // 8), mode)
        results, cfg_cost, t0 = [], 0.0, time.time()
        for r in rows:
            # 지금까지 문항당 평균 비용으로 다음 문항을 예상해서, 예산을 넘길 것 같으면 중단
            if done_q and spent + spent / done_q > args.budget:
                print(f"⛔ 예산 ${args.budget:.2f} 도달 예상 → 중단 (사용 ${spent:.3f})")
                stopped = True
                break
            with get_usage_metadata_callback() as cb:
                pred = chain.invoke(r["question"])
                v = judge.invoke({"question": r["question"], "answer": r["answer"], "prediction": pred})
            c = cost_of(cb.usage_metadata)
            spent += c
            cfg_cost += c
            done_q += 1
            results.append({**r, "prediction": pred, "verdict": v.verdict, "reason": v.reason,
                            "cost_usd": round(c, 5)})
            print(f"[{cfg}] #{r['id']:>2} {v.verdict:<9} ${c:.4f} (누적 ${spent:.3f})  {r['question']}")

        if results:
            out_path = HERE / "results" / f"answer_{size}_{mode}.jsonl"
            out_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in results) + "\n",
                                encoding="utf-8")
            n = len(results)
            counts = {k: sum(1 for x in results if x["verdict"] == k) for k in SCORE}
            summary.append({"config": cfg, "n": n, **counts,
                            "score": sum(SCORE[x["verdict"]] for x in results) / n,
                            "cost": cfg_cost, "sec": time.time() - t0})
        if stopped:
            break

    lines = ["# 답변 평가 결과", "",
             f"채점 모델: {args.judge_model} / 총 비용: ${spent:.3f}", "",
             "| 설정 | 문항 | correct | partial | incorrect | 점수 | 비용($) | 소요(초) |",
             "|---|---|---|---|---|---|---|---|"]
    for s in summary:
        lines.append(f"| {s['config']} | {s['n']} | {s['correct']} | {s['partial']} | "
                     f"{s['incorrect']} | {s['score']:.2f} | {s['cost']:.3f} | {s['sec']:.0f} |")
    report = "\n".join(lines)
    print("\n" + report)
    (HERE / "results" / "answer.md").write_text(report + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
