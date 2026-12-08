"""data/ 폴더의 문서(.md, .txt, .pdf)를 쪼개서 Chroma 벡터DB에 저장."""
import shutil

from langchain_core.documents import Document
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src import config
from src.vectorstore import get_vectorstore


def load_documents():
    docs = []
    for path in sorted(config.DATA_DIR.rglob("*")):
        if path.name == "README.md":  # data/ 안내문은 검색 대상 아님
            continue
        src = str(path.relative_to(config.DATA_DIR))
        if path.suffix.lower() in {".md", ".txt"}:
            docs.append(Document(page_content=path.read_text(encoding="utf-8"),
                                 metadata={"source": src}))
        elif path.suffix.lower() == ".pdf":
            for i, page in enumerate(PdfReader(path).pages, start=1):
                docs.append(Document(page_content=page.extract_text() or "",
                                     metadata={"source": src, "page": i}))
    return docs


def split_documents(docs, chunk_size: int = config.CHUNK_SIZE,
                    chunk_overlap: int = config.CHUNK_OVERLAP):
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    return splitter.split_documents(docs)


def main():
    docs = load_documents()
    if not docs:
        print(f"{config.DATA_DIR} 에 문서가 없습니다.")
        return

    chunks = split_documents(docs)

    # 매번 새로 인덱싱 (토이 프로젝트용 단순화)
    shutil.rmtree(config.CHROMA_DIR, ignore_errors=True)
    get_vectorstore().add_documents(chunks)
    print(f"문서 {len(docs)}개 → 청크 {len(chunks)}개 저장 완료 ({config.CHROMA_DIR})")


if __name__ == "__main__":
    main()
