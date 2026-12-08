"""벡터DB(.chroma)에 뭐가 들어있는지 확인.

  python -m src.db_stats                 # 파일별 청크 수
  python -m src.db_stats meeting_notes.md  # 특정 파일의 청크 내용 미리보기
"""
import sys
from collections import Counter

from src.vectorstore import get_vectorstore


def main():
    db = get_vectorstore()
    data = db.get(include=["metadatas", "documents"])  # 저장된 전체 청크
    metas, texts = data["metadatas"], data["documents"]

    if len(sys.argv) > 1:
        src = sys.argv[1]
        rows = [(m, t) for m, t in zip(metas, texts) if m.get("source") == src]
        print(f"{src}: 청크 {len(rows)}개\n")
        for i, (m, t) in enumerate(rows[:5], 1):
            page = f" p.{m['page']}" if "page" in m else ""
            print(f"── #{i}{page} ({len(t)}자)\n{t[:200]}\n")
        return

    print(f"전체 청크: {len(texts)}개")
    for src, n in Counter(m.get("source") for m in metas).most_common():
        print(f"  {n:5d}  {src}")


if __name__ == "__main__":
    main()
