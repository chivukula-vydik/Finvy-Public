import os
import pytest

os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("QDRANT_CLOUD_URL", "http://localhost:6333")
os.environ.setdefault("QDRANT_API_KEY", "test-key")


class TestEmbedder:
    def test_get_embeddings_returns_instance(self):
        from rag.embedder import get_embeddings
        emb = get_embeddings()
        assert emb is not None

    def test_get_embeddings_is_singleton(self):
        from rag.embedder import get_embeddings
        a = get_embeddings()
        b = get_embeddings()
        assert a is b

    def test_embed_dim_is_768(self):
        from rag.embedder import EMBED_DIM
        assert EMBED_DIM == 768


from langchain_core.documents import Document


class TestChunker:
    def test_chunk_articles_returns_documents(self):
        from rag.chunker import chunk_articles
        articles = [{
            "source": "Test Source",
            "source_type": "news",
            "url": "https://example.com/article1",
            "title": "Test Company Reports Strong Q4 Earnings",
            "body": "Test Company reported quarterly earnings that beat analyst expectations. " * 20,
            "scraped_at": "2026-05-14T10:00:00+00:00",
        }]
        docs = chunk_articles(articles, "TCS.NS")
        assert len(docs) > 0
        assert all(isinstance(d, Document) for d in docs)

    def test_chunk_has_required_metadata(self):
        from rag.chunker import chunk_articles
        articles = [{
            "source": "ET",
            "source_type": "news",
            "url": "https://example.com/a",
            "title": "Test Title",
            "body": "Some body text that is long enough to be chunked properly. " * 10,
            "scraped_at": "2026-05-14T10:00:00+00:00",
        }]
        docs = chunk_articles(articles, "TCS.NS")
        meta = docs[0].metadata
        assert "ticker" in meta
        assert "source" in meta
        assert "source_type" in meta
        assert "url" in meta
        assert "recency_weight" in meta
        assert meta["ticker"] == "TCS.NS"

    def test_title_chunk_is_marked(self):
        from rag.chunker import chunk_articles
        articles = [{
            "source": "ET",
            "source_type": "news",
            "url": "https://example.com/a",
            "title": "Big Headline About TCS Stock",
            "body": "Body text. " * 30,
            "scraped_at": "2026-05-14T10:00:00+00:00",
        }]
        docs = chunk_articles(articles, "TCS.NS")
        title_docs = [d for d in docs if d.metadata.get("is_title")]
        assert len(title_docs) >= 1

    def test_technicals_chunk_added(self):
        from rag.chunker import chunk_articles
        articles = [{
            "source": "ET",
            "source_type": "news",
            "url": "https://example.com/a",
            "title": "Headline",
            "body": "Body. " * 20,
            "scraped_at": "2026-05-14T10:00:00+00:00",
        }]
        risk = {"beta": 1.2, "rsi": 55, "sharpe_proxy": 0.8, "volume_buy_pct": 52}
        docs = chunk_articles(articles, "TCS.NS", risk=risk)
        tech_docs = [d for d in docs if d.metadata.get("source_type") == "technical"]
        assert len(tech_docs) == 1


class TestQdrantStore:
    def test_collection_name_format(self):
        from rag.qdrant_store import collection_name
        name = collection_name("TCS.NS")
        assert name.startswith("tcs_ns_")
        assert len(name.split("_")) >= 4

    def test_get_client_returns_client(self):
        from rag.qdrant_store import get_client
        client = get_client()
        assert client is not None

    def test_is_qdrant_cloud_reachable(self):
        from dotenv import load_dotenv
        load_dotenv()
        from rag.qdrant_store import is_qdrant_cloud_reachable
        assert is_qdrant_cloud_reachable() is True


class TestRetriever:
    def test_detect_intent_technical(self):
        from rag.retriever import detect_intent
        assert detect_intent("What is the RSI for TCS?") == "technical"

    def test_detect_intent_macro(self):
        from rag.retriever import detect_intent
        assert detect_intent("What are FII flows this week?") == "macro"

    def test_detect_intent_expert(self):
        from rag.retriever import detect_intent
        assert detect_intent("What is the analyst target price?") == "expert_call"

    def test_detect_intent_none(self):
        from rag.retriever import detect_intent
        assert detect_intent("Tell me about quarterly results") is None

    def test_build_bm25_retriever(self):
        from rag.retriever import build_bm25_retriever
        docs = [
            Document(page_content="TCS reported strong earnings", metadata={"ticker": "TCS.NS"}),
            Document(page_content="Infosys beat expectations", metadata={"ticker": "INFY.NS"}),
        ]
        retriever = build_bm25_retriever(docs)
        assert retriever is not None
        results = retriever.invoke("earnings")
        assert len(results) > 0


class TestChatEngine:
    def test_format_context(self):
        from rag.chat_engine import _format_context
        docs = [
            Document(
                page_content="Test chunk content",
                metadata={"source": "ET", "recency_weight": 0.9}
            ),
        ]
        ctx = _format_context(docs)
        assert "Test chunk content" in ctx
        assert "[1]" in ctx
        assert "ET" in ctx
