"""터미널 RAG 챗봇. 먼저 `python -m src.ingest` 로 문서를 인덱싱하세요."""
from src.rag import build_chain


def main():
    chain = build_chain()
    print("질문을 입력하세요 (종료: exit)")
    while True:
        q = input("\n> ").strip()
        if q.lower() in {"exit", "quit", ""}:
            break
        for chunk in chain.stream(q):
            print(chunk, end="", flush=True)
        print()


if __name__ == "__main__":
    main()
