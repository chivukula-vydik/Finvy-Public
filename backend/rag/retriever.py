import re
from typing import Optional
from langchain_core.documents import Document
try:
    from langchain_classic.retrievers import EnsembleRetriever  # langchain >= 1.0
except ImportError:
    from langchain.retrievers import EnsembleRetriever  # langchain 0.2.x (Docker pin)
from langchain_community.retrievers import BM25Retriever
from rag.qdrant_store import get_vector_store

_INTENT_PATTERNS = {
    "expert_call": [
        r"analyst", r"broker", r"rating", r"target price", r"buy|sell|hold",
        r"recommendation", r"kotak|icici|motilal|hdfc sec|iifl|zerodha",
        r"upgrade|downgrade", r"price target",
    ],
    "technical": [
        r"rsi|macd|bollinger|moving average|ema|sma",
        r"overbought|oversold|support|resistance",
        r"technical|chart|momentum|trend",
        r"beta|sharpe|volatility",
    ],
    "macro": [
        r"fii|dii|foreign|institutional",
        r"usd|inr|dollar|rupee|currency",
        r"nasdaq|dow|s&p|global market",
        r"inflation|cpi|rbi|repo rate|interest rate",
        r"sector|nifty it|bank nifty",
    ],
}

_bm25_cache: dict[str, BM25Retriever] = {}


def detect_intent(query: str) -> Optional[str]:
    q = query.lower()
    for intent, patterns in _INTENT_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, q):
                return intent
    return None


def build_bm25_retriever(documents: list[Document], k: int = 15) -> BM25Retriever:
    return BM25Retriever.from_documents(documents, k=k)


def cache_bm25(ticker: str, documents: list[Document]) -> None:
    from rag.qdrant_store import collection_name
    key = collection_name(ticker)
    _bm25_cache[key] = build_bm25_retriever(documents)
    print(f"[Retriever] Cached BM25 retriever for {key} ({len(documents)} docs)")


def retrieve(ticker: str, query: str, top_k: int = 8) -> list[Document]:
    from rag.qdrant_store import collection_name

    intent = detect_intent(query)
    print(f"[Retriever] query='{query[:60]}' intent={intent}")

    store = get_vector_store(ticker)
    dense_retriever = store.as_retriever(search_kwargs={"k": top_k})

    key = collection_name(ticker)
    bm25 = _bm25_cache.get(key)

    if bm25:
        hybrid = EnsembleRetriever(
            retrievers=[dense_retriever, bm25],
            weights=[0.6, 0.4],
        )
        results = hybrid.invoke(query)
    else:
        results = dense_retriever.invoke(query)

    print(f"[Retriever] returning {len(results)} chunks (bm25_cached={'yes' if bm25 else 'no'})")
    return results[:top_k]
