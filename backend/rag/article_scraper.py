"""
rag/article_scraper.py
======================
Fetches articles for a ticker from multiple sources.
Sources: NewsAPI (primary), Yahoo Finance (ticker-specific), expert views (scraped).
"""

import os
import requests
from bs4 import BeautifulSoup
import re
import time
import random
from datetime import datetime, timezone, timedelta
from typing import Optional
import yfinance as yf

_UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]

def _ua(): return random.choice(_UA_POOL)

def _headers(referer="https://www.google.com/"):
    return {
        "User-Agent":      _ua(),
        "Accept":          "text/html,application/xhtml+xml,*/*;q=0.8",
        "Accept-Language": "en-IN,en;q=0.9",
        "Referer":         referer,
        "Connection":      "keep-alive",
    }

def _fetch(url: str, timeout=12) -> Optional[BeautifulSoup]:
    try:
        r = requests.get(url, headers=_headers(), timeout=timeout, allow_redirects=True)
        if r.status_code == 200 and "text/html" in r.headers.get("Content-Type", ""):
            return BeautifulSoup(r.text, "html.parser")
    except Exception as e:
        print(f"[Scraper] fetch failed {url[:60]}: {e}")
    return None

def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"(Subscribe|Sign up|Newsletter|Advertisement|Also Read)[^\.\n]{0,120}", "", text, flags=re.I)
    return text.strip()

def get_company_name(ticker: str) -> str:
    try:
        info = yf.Ticker(ticker).info
        return info.get("longName") or info.get("shortName") or ticker.replace(".NS","").replace(".BO","")
    except Exception:
        return ticker.replace(".NS","").replace(".BO","")


# ── Source: NewsAPI ──────────────────────────────────────────────────────────

def fetch_newsapi(company_name: str, bare: str) -> list:
    api_key = os.environ.get("NEWS_API_KEY")
    if not api_key:
        print("[Scraper] NEWS_API_KEY not set, skipping NewsAPI")
        return []

    articles = []
    from_date = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d")  # NewsAPI free tier lags 24h; days=1 returns 0
    short_name = company_name.split(" Limited")[0].split(" Ltd")[0].strip()
    query = f'"{short_name}" AND (stock OR shares OR NSE OR earnings OR revenue)'

    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": query,
                "from": from_date,
                "sortBy": "relevancy",
                "language": "en",
                "pageSize": 15,
                "apiKey": api_key,
            },
            timeout=15,
        )
        data = resp.json()

        if data.get("status") != "ok":
            print(f"[Scraper] NewsAPI error: {data.get('message', 'unknown')}")
            return []

        for item in data.get("articles", []):
            title = item.get("title") or ""
            if title == "[Removed]":
                continue
            description = item.get("description") or ""
            content = item.get("content") or ""
            body = _clean(f"{description} {content}") if content else _clean(description)
            if not body or len(body) < 50:
                body = title

            articles.append({
                "source": item.get("source", {}).get("name", "NewsAPI"),
                "source_type": "news",
                "url": item.get("url", ""),
                "title": title,
                "body": body,
                "scraped_at": item.get("publishedAt") or datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        print(f"[Scraper] NewsAPI failed: {e}")

    return articles


# ── Source: Yahoo Finance ────────────────────────────────────────────────────

def scrape_yfinance_articles(ticker: str) -> list:
    articles = []
    try:
        for item in (yf.Ticker(ticker).news or [])[:8]:
            url   = (item.get("link") or
                     (item.get("content") or {}).get("canonicalUrl", {}).get("url") or
                     (item.get("content") or {}).get("clickThroughUrl", {}).get("url"))
            title = (item.get("title") or (item.get("content") or {}).get("title") or "")
            if not url: continue
            articles.append({
                "source":      item.get("publisher", "Yahoo Finance"),
                "source_type": "news",
                "url":         url,
                "title":       title,
                "body":        title,
                "scraped_at":  datetime.now(timezone.utc).isoformat(),
            })
    except Exception as e:
        print(f"[Scraper] yfinance articles failed: {e}")
    return articles


# ── Source: Expert views (scraped) ───────────────────────────────────────────

def scrape_expert_views(company_name: str, bare: str) -> list:
    results = []
    slug    = company_name.lower().replace(" ","-")

    mc_url = f"https://www.moneycontrol.com/stocks/advice/stock-advice.php?sc_id={bare}"
    soup   = _fetch(mc_url)
    if soup:
        for block in soup.find_all(class_=re.compile(r"rec|advice|analyst|expert", re.I))[:5]:
            text = block.get_text(" ", strip=True)
            if len(text) > 50:
                rating = "hold"
                for r in ["strong buy","buy","strong sell","sell","accumulate","reduce","hold"]:
                    if r in text.lower(): rating = r; break
                tm = re.search(r"target[:\s]+(?:Rs\.?|₹)?\s*(\d[\d,]+)", text, re.I)
                results.append({"source":"Moneycontrol Expert Views","source_type":"expert_call","url":mc_url,
                                "title":f"Analyst view on {company_name}","body":text,
                                "rating":rating,"target_price":tm.group(1).replace(",","") if tm else None,
                                "scraped_at":datetime.now(timezone.utc).isoformat()})

    et_url = f"https://economictimes.indiatimes.com/markets/stocks/recos/{slug}-analyst-recommendations/stockanalysis.cms"
    soup   = _fetch(et_url)
    if soup:
        for row in soup.find_all("tr")[:8]:
            cells = row.find_all("td")
            if len(cells) >= 3:
                text = " | ".join(c.get_text(strip=True) for c in cells)
                if len(text) > 30:
                    results.append({"source":"ET Analyst Tracker","source_type":"expert_call","url":et_url,
                                    "title":f"ET analyst recommendation: {company_name}","body":text,
                                    "scraped_at":datetime.now(timezone.utc).isoformat()})
    return results[:6]


# ── Master ingestion ────────────────────────────────────────────────────────

def ingest_ticker(ticker: str) -> list:
    bare         = ticker.replace(".NS","").replace(".BO","")
    company_name = get_company_name(ticker)
    print(f"[Scraper] Ingesting {ticker} ({company_name})...")

    all_articles = []

    news_arts = fetch_newsapi(company_name, bare)
    print(f"[Scraper] NewsAPI: {len(news_arts)}")
    all_articles.extend(news_arts)

    yf_arts = scrape_yfinance_articles(ticker)
    print(f"[Scraper] Yahoo Finance: {len(yf_arts)}")
    all_articles.extend(yf_arts)

    try:
        exp = scrape_expert_views(company_name, bare)
        print(f"[Scraper] Expert views: {len(exp)}")
        all_articles.extend(exp)
    except Exception as e:
        print(f"[Scraper] Expert scraper failed: {e}")

    seen, deduped = set(), []
    for a in all_articles:
        url = a.get("url","")
        if url not in seen:
            seen.add(url)
            a["ticker"] = ticker
            deduped.append(a)

    print(f"[Scraper] Total unique: {len(deduped)}")
    return deduped
