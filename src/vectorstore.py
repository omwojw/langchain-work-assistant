from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings

from src import config


def get_embeddings() -> HuggingFaceEmbeddings:
    # 로컬에서 돌아가는 임베딩 모델 (API 키/비용 없음, 첫 실행 시 다운로드)
    return HuggingFaceEmbeddings(
        model_name=config.EMBEDDING_MODEL,
        encode_kwargs={"normalize_embeddings": True},
    )


def get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=config.COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=str(config.CHROMA_DIR),
    )
