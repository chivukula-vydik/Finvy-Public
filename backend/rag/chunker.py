import re
import hashlib
from datetime import datetime, timezone
from typing import Optional
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document


CHUNK_SIZE = 1200
CHUNK_OVERLAP = 200

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    separators=["\n\n", "\n", ". ", " "],
)


def _recency_weight(scraped_at: str) -> float:
    try:
        dt = datetime.fromisoformat(scraped_at.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        hours = (now - dt).total_seconds() / 3600
        if hours < 8:   return 1.0
        if hours < 24:  return 0.9
        if hours < 48:  return 0.7
        if hours < 96:  return 0.5
        return 0.3
    except Exception:
        return 0.5


def _clean_chunk_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(
        r"(Also read|Read also|Read more|Subscribe now|Sign in|Advertisement"
        r"|Disclaimer|DISCLAIMER|ET Online|PTI|Reuters)[^\.\n]{0,100}",
        "", text, flags=re.I
    )
    text = re.sub(r"\(Disclaimer:.*?\)", "", text, flags=re.I | re.S)
    return text.strip()


def _chunk_id(ticker: str, source: str, idx: int, text: str) -> str:
    raw = f"{ticker}:{source}:{idx}:{text[:50]}"
    return hashlib.md5(raw.encode()).hexdigest()


def technicals_to_nl(ticker: str, risk: dict) -> str:
    parts = []
    beta = risk.get("beta", 0)
    rsi = risk.get("rsi", 50)
    sharpe = risk.get("sharpe_proxy", 0)
    vol_buy = risk.get("volume_buy_pct")

    if beta:
        label = "high-beta (volatile)" if beta > 1.5 else "low-beta (defensive)" if beta < 0.8 else "market-neutral"
        parts.append(f"{ticker} has a beta of {beta:.2f}, making it {label} relative to the Nifty 50.")
    if rsi:
        if rsi > 70:
            parts.append(f"RSI is at {rsi:.1f}, indicating overbought conditions.")
        elif rsi < 30:
            parts.append(f"RSI is at {rsi:.1f}, indicating oversold conditions.")
        else:
            parts.append(f"RSI is at {rsi:.1f}, in neutral territory.")
    if sharpe:
        label = "strong risk-adjusted returns" if sharpe > 1 else "poor risk-adjusted returns" if sharpe < 0 else "average risk-adjusted returns"
        parts.append(f"The annualised Sharpe ratio is {sharpe:.2f}, suggesting {label}.")
    if vol_buy is not None:
        if vol_buy > 60:
            parts.append(f"Volume analysis shows {vol_buy:.0f}% of recent sessions closed above their open, indicating buying pressure.")
        elif vol_buy < 40:
            parts.append(f"Volume analysis shows only {vol_buy:.0f}% of sessions closed above their open, suggesting selling pressure.")

    return " ".join(parts) if parts else f"Technical data for {ticker} is being computed."


def macro_to_nl(ticker: str) -> str:
    parts = []
    try:
        import yfinance as yf
        usdinr = yf.Ticker("USDINR=X").fast_info
        if hasattr(usdinr, "last_price") and usdinr.last_price:
            rate = round(float(usdinr.last_price), 2)
            parts.append(f"USD/INR is currently at {rate}.")
        qqq = yf.Ticker("QQQ").history(period="2d", interval="1d")
        if not qqq.empty and len(qqq) >= 2:
            prev = float(qqq["Close"].iloc[-2])
            curr = float(qqq["Close"].iloc[-1])
            chg = round(((curr - prev) / prev) * 100, 2)
            label = "positive" if chg > 0 else "negative"
            parts.append(f"NASDAQ (QQQ) moved {'+' if chg > 0 else ''}{chg}% last session, a {label} cue for IT/tech stocks.")
    except Exception as e:
        print(f"[Chunker] macro_to_nl failed: {e}")

    return " ".join(parts) if parts else "Macro data temporarily unavailable."


def chunk_articles(articles: list, ticker: str, risk: Optional[dict] = None) -> list[Document]:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    documents: list[Document] = []
    chunk_idx = 0

    for article in articles:
        source = article.get("source", "Unknown")
        source_type = article.get("source_type", "news")
        url = article.get("url", "")
        title = _clean_chunk_text(article.get("title", ""))
        body = _clean_chunk_text(article.get("body", ""))
        scraped_at = article.get("scraped_at", today)
        recency = _recency_weight(scraped_at)

        base_meta = {
            "ticker": ticker,
            "source": source,
            "source_type": source_type,
            "url": url,
            "title": title,
            "scraped_at": scraped_at,
            "recency_weight": recency,
        }

        if title:
            documents.append(Document(
                page_content=f"[{source}] {ticker} - {title}",
                metadata={**base_meta, "is_title": True, "is_lede": False,
                          "chunk_id": _chunk_id(ticker, source, chunk_idx, title)},
            ))
            chunk_idx += 1

        if not body:
            continue

        words = body.split()
        lede_text = " ".join(words[:120])
        if lede_text:
            documents.append(Document(
                page_content=f"[{source}] {ticker} - {title}: {lede_text}",
                metadata={**base_meta, "is_title": False, "is_lede": True,
                          "chunk_id": _chunk_id(ticker, source, chunk_idx, lede_text)},
            ))
            chunk_idx += 1

        remaining = " ".join(words[100:])
        if remaining:
            splits = _splitter.split_text(remaining)
            for piece in splits:
                piece = piece.strip()
                if not piece or len(piece) < 80:
                    continue
                documents.append(Document(
                    page_content=f"[{source}] {ticker} - {title}: {piece}",
                    metadata={**base_meta, "is_title": False, "is_lede": False,
                              "chunk_id": _chunk_id(ticker, source, chunk_idx, piece)},
                ))
                chunk_idx += 1

    if risk:
        tech_text = technicals_to_nl(ticker, risk)
        if tech_text:
            documents.append(Document(
                page_content=f"[Technical Analysis] {tech_text}",
                metadata={"ticker": ticker, "source": "Technical Analysis",
                          "source_type": "technical", "url": "", "title": f"Technical indicators for {ticker}",
                          "scraped_at": today, "recency_weight": 1.0,
                          "is_title": False, "is_lede": False,
                          "chunk_id": _chunk_id(ticker, "technical", chunk_idx, tech_text)},
            ))
            chunk_idx += 1

    macro_text = macro_to_nl(ticker)
    if macro_text:
        documents.append(Document(
            page_content=f"[Macro Context] {macro_text}",
            metadata={"ticker": ticker, "source": "Macro Context",
                      "source_type": "macro", "url": "", "title": "Macro and sector context",
                      "scraped_at": today, "recency_weight": 1.0,
                      "is_title": False, "is_lede": False,
                      "chunk_id": _chunk_id(ticker, "macro", chunk_idx, macro_text)},
        ))

    print(f"[Chunker] {ticker}: {len(documents)} chunks from {len(articles)} articles")
    return documents
