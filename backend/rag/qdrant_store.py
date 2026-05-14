import os
from datetime import datetime, timezone
from typing import Optional
from qdrant_client import QdrantClient
from langchain_qdrant import QdrantVectorStore
from langchain_core.documents import Document
from rag.embedder import get_embeddings

_client: Optional[QdrantClient] = None


def get_client() -> QdrantClient:
    global _client
    if _client is None:
        api_key = os.environ.get("QDRANT_API_KEY", "")
        kwargs = {"url": os.environ["QDRANT_CLOUD_URL"]}
        if api_key:
            kwargs["api_key"] = api_key
        _client = QdrantClient(**kwargs)
    return _client


def collection_name(ticker: str) -> str:
    date = datetime.now(timezone.utc).strftime("%Y_%m_%d")
    safe = ticker.replace(".", "_").replace("^", "").lower()
    return f"{safe}_{date}"


def _ensure_collection(name: str) -> None:
    client = get_client()
    existing = [c.name for c in client.get_collections().collections]
    if name not in existing:
        from qdrant_client.models import Distance, VectorParams
        from rag.embedder import EMBED_DIM
        client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(size=EMBED_DIM, distance=Distance.COSINE),
        )
        print(f"[Qdrant] Created collection: {name}")


def get_vector_store(ticker: str) -> QdrantVectorStore:
    col = collection_name(ticker)
    _ensure_collection(col)
    return QdrantVectorStore(
        client=get_client(),
        collection_name=col,
        embedding=get_embeddings(),
    )


def upsert_documents(documents: list[Document], ticker: str) -> int:
    if not documents:
        return 0
    store = get_vector_store(ticker)
    store.add_documents(documents)
    print(f"[Qdrant] Upserted {len(documents)} documents into {collection_name(ticker)}")
    return len(documents)


def collection_exists_today(ticker: str) -> bool:
    col = collection_name(ticker)
    existing = [c.name for c in get_client().get_collections().collections]
    return col in existing


def get_collection_stats(ticker: str) -> dict:
    col = collection_name(ticker)
    try:
        info = get_client().get_collection(col)
        return {
            "collection": col,
            "points": info.points_count,
            "status": info.status,
        }
    except Exception:
        return {"collection": col, "points": 0, "status": "not_found"}


def is_qdrant_cloud_reachable() -> bool:
    try:
        get_client().get_collections()
        return True
    except Exception:
        return False
