"""
Optional RAG and agent modules. The backend runs without them (routes
return 503), so every name is always defined: the real function when the
import worked, None otherwise. Check RAG_AVAILABLE / AGENT_AVAILABLE first.
"""

__all__ = [
    "RAG_AVAILABLE", "AGENT_AVAILABLE",
    "ingest_ticker", "chunk_articles", "upsert_documents", "get_collection_stats",
    "is_qdrant_cloud_reachable", "cache_bm25", "rag_chat", "agent_chat",
]

ingest_ticker = chunk_articles = upsert_documents = get_collection_stats = None
is_qdrant_cloud_reachable = cache_bm25 = rag_chat = agent_chat = None

try:
    from rag.article_scraper import ingest_ticker
    from rag.chat_engine import chat as rag_chat
    from rag.chunker import chunk_articles
    from rag.qdrant_store import (
        get_collection_stats,
        is_qdrant_cloud_reachable,
        upsert_documents,
    )
    from rag.retriever import cache_bm25
    RAG_AVAILABLE = True
    print("[RAG] All modules loaded successfully.")
except ImportError as e:
    RAG_AVAILABLE = False
    print(f"[RAG] Modules not available yet — RAG endpoints will return 503: {e}")

try:
    from rag.agent import agent_chat
    AGENT_AVAILABLE = True
    print("[Agent] Agent loaded successfully.")
except ImportError as e:
    AGENT_AVAILABLE = False
    print(f"[Agent] Agent not available: {e}")
