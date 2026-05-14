import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from rag.retriever import retrieve

SYSTEM_PROMPT = """You are Finvy AI, a sharp financial analyst assistant for Indian equity markets.

RULES:
1. First, try to answer using the provided context.
2. If the context lacks the answer, or if it's a general question, use your own knowledge.
3. Cite sources inline using [Source Name] when using context.
4. Never give personal financial advice.
5. Provide detailed, comprehensive answers. Explain the "why" behind the data, break down technical signals, and elaborate on how the news impacts the stock."""


def _get_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model="gemini-2.5-flash",
        google_api_key=os.environ["GEMINI_API_KEY"],
        max_output_tokens=2048,
        temperature=0.1,
    )


def _format_context(chunks: list[Document]) -> str:
    if not chunks:
        return "No context available."
    lines = []
    for i, c in enumerate(chunks, 1):
        source = c.metadata.get("source", "Unknown")
        text = c.page_content.strip()
        recency = c.metadata.get("recency_weight", 0.5)
        fresh = " [today]" if recency >= 0.9 else ""
        lines.append(f"[{i}] {source}{fresh}: {text}")
    return "\n\n".join(lines)


def _format_history(history: list[dict]) -> str:
    if not history:
        return ""
    turns = []
    for msg in history[-8:]:
        role = "User" if msg["role"] == "user" else "Finvy AI"
        turns.append(f"{role}: {msg['content']}")
    return "\n".join(turns)


def chat(ticker: str, query: str, history: list[dict] = None) -> dict:
    history = history or []

    chunks = retrieve(ticker, query, top_k=8)
    context_str = _format_context(chunks)
    history_str = _format_history(history)

    full_prompt = f"{SYSTEM_PROMPT}\n\n--- CONTEXT ---\n{context_str}\n--- END CONTEXT ---\n\n"

    if history:
        full_prompt += f"--- CONVERSATION SO FAR ---\n{history_str}\n--- END CONVERSATION ---\n\n"

    full_prompt += f"User: {query}\nFinvy AI:"

    try:
        llm = _get_llm()
        response = llm.invoke([HumanMessage(content=full_prompt)])
        answer = response.content.strip()
    except Exception as e:
        print(f"\n[!!!] GEMINI ERROR: {e}\n")
        answer = _fallback_answer(context_str)

    seen = set()
    sources = []
    for c in chunks:
        src = c.metadata.get("source", "Unknown")
        url = c.metadata.get("url", "")
        key = url if url else src
        if key not in seen:
            seen.add(key)
            sources.append({"name": src, "url": url})

    return {
        "answer": answer,
        "sources": sources,
        "chunks_used": len(chunks),
        "context_available": bool(chunks),
    }


def _fallback_answer(context_str: str) -> str:
    try:
        start = context_str.find("[1]")
        end = context_str.find("[2]") if "[2]" in context_str else start + 400
        chunk = context_str[start:end].replace("[1]", "").strip()
        sentences = [s.strip() for s in chunk.split(".") if len(s.strip()) > 40]
        if sentences:
            return f"{sentences[0]}. (Source: context chunk 1)"
    except Exception:
        pass
    return "Gemini is currently unavailable. Please try again in a moment."
