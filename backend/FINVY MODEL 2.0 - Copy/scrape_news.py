"""
scrape_news.py  —  Finvy Bulk Historical News Scraper  (Phase 1 fixes)
=======================================================================
Phase 1 fixes applied:
  1.5  ADDED Moneycontrol RSS (India's largest financial portal)
         → 2-3 years back, higher quality than Google News for Indian stocks
         → adds ~150+ headlines/ticker/year
  1.6  ADDED scored_at timestamp to sentiment_daily.csv
         → collect_train.py can now warn if scores are stale
  1.7  IMPROVED BSE/NSE retry logic
         → exponential backoff, better error classification
         → Playwright fallback hint for NSE 403s

Sources (updated):
  google       — Google News RSS (1 year, 100+ items/query)
  yahoo        — Yahoo Finance RSS (recent ~30 items/ticker)
  moneycontrol — Moneycontrol RSS (2-3 years, India-specific, HIGH QUALITY)
  bse          — BSE corporate filings (10 years back)
  nse          — NSE announcements (3+ years back)
  et           — Economic Times topic RSS

Usage:
  python scrape_news.py --tickers TCS.NS INFY.NS RELIANCE.NS --years 3
  python scrape_news.py --years 3                # full Nifty 50
  python scrape_news.py --source google,moneycontrol,bse --years 3
"""

import argparse
import calendar
import hashlib
import logging
import random
import re
import time
from datetime import date as _date
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote_plus

import feedparser
import pandas as pd
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("news_scrape.log"),
    ],
)
log = logging.getLogger("scraper")


# ── Universe ──────────────────────────────────────────────────────────────────
NIFTY_50 = [
    "RELIANCE.NS","TCS.NS","HDFCBANK.NS","INFY.NS","ICICIBANK.NS",
    "HINDUNILVR.NS","ITC.NS","SBIN.NS","BHARTIARTL.NS","KOTAKBANK.NS",
    "LT.NS","AXISBANK.NS","ASIANPAINT.NS","MARUTI.NS","SUNPHARMA.NS",
    "TITAN.NS","ULTRACEMCO.NS","BAJFINANCE.NS","WIPRO.NS","ONGC.NS",
    "POWERGRID.NS","NTPC.NS","TECHM.NS","BAJAJFINSV.NS","HCLTECH.NS",
    "M&M.NS","TATAMOTORS.NS","ADANIENT.NS","ADANIPORTS.NS","COALINDIA.NS",  # FIX: added M&M.NS
    "JSWSTEEL.NS","TATASTEEL.NS","HEROMOTOCO.NS","DIVISLAB.NS","DRREDDY.NS",  # FIX: added DIVISLAB.NS
    "CIPLA.NS","APOLLOHOSP.NS","EICHERMOT.NS","GRASIM.NS","NESTLEIND.NS",  # FIX: added GRASIM.NS
    "SBILIFE.NS","HDFCLIFE.NS","INDUSINDBK.NS","TATACONSUM.NS",
    "HINDALCO.NS","BPCL.NS","BRITANNIA.NS","BAJAJ-AUTO.NS","SHREECEM.NS","ZOMATO.NS",  # FIX: added SHREECEM.NS
]

TICKER_TO_NAME = {
    "RELIANCE.NS":"Reliance Industries","TCS.NS":"Tata Consultancy Services",
    "HDFCBANK.NS":"HDFC Bank","INFY.NS":"Infosys","ICICIBANK.NS":"ICICI Bank",
    "HINDUNILVR.NS":"Hindustan Unilever","ITC.NS":"ITC Limited",
    "SBIN.NS":"State Bank of India","BHARTIARTL.NS":"Bharti Airtel",
    "KOTAKBANK.NS":"Kotak Mahindra Bank","LT.NS":"Larsen Toubro",
    "AXISBANK.NS":"Axis Bank","ASIANPAINT.NS":"Asian Paints",
    "MARUTI.NS":"Maruti Suzuki","SUNPHARMA.NS":"Sun Pharma",
    "TITAN.NS":"Titan Company","ULTRACEMCO.NS":"UltraTech Cement",
    "BAJFINANCE.NS":"Bajaj Finance","WIPRO.NS":"Wipro","ONGC.NS":"ONGC",
    "POWERGRID.NS":"Power Grid","NTPC.NS":"NTPC","TECHM.NS":"Tech Mahindra",
    "BAJAJFINSV.NS":"Bajaj Finserv","HCLTECH.NS":"HCL Technologies",
    "TATAMOTORS.NS":"Tata Motors","ADANIENT.NS":"Adani Enterprises",
    "ADANIPORTS.NS":"Adani Ports","COALINDIA.NS":"Coal India",
    "JSWSTEEL.NS":"JSW Steel","TATASTEEL.NS":"Tata Steel",
    "HEROMOTOCO.NS":"Hero MotoCorp","DRREDDY.NS":"Dr Reddys",
    "CIPLA.NS":"Cipla","APOLLOHOSP.NS":"Apollo Hospitals",
    "EICHERMOT.NS":"Eicher Motors","NESTLEIND.NS":"Nestle India",
    "SBILIFE.NS":"SBI Life","HDFCLIFE.NS":"HDFC Life",
    "INDUSINDBK.NS":"IndusInd Bank","TATACONSUM.NS":"Tata Consumer",
    "HINDALCO.NS":"Hindalco","BPCL.NS":"BPCL",
    "BRITANNIA.NS":"Britannia","BAJAJ-AUTO.NS":"Bajaj Auto","ZOMATO.NS":"Zomato",
    # FIX: 4 tickers were missing — sentiment was 0.0 for ALL their days
    "M&M.NS":"Mahindra and Mahindra","DIVISLAB.NS":"Divi Laboratories",
    "GRASIM.NS":"Grasim Industries","SHREECEM.NS":"Shree Cement",
}

BSE_CODES = {
    "RELIANCE.NS":"500325","TCS.NS":"532540","HDFCBANK.NS":"500180",
    "INFY.NS":"500209","ICICIBANK.NS":"532174","HINDUNILVR.NS":"500696",
    "ITC.NS":"500875","SBIN.NS":"500112","BHARTIARTL.NS":"532454",
    "KOTAKBANK.NS":"500247","LT.NS":"500510","AXISBANK.NS":"532215",
    "ASIANPAINT.NS":"500820","MARUTI.NS":"532500","SUNPHARMA.NS":"524715",
    "TITAN.NS":"500114","ULTRACEMCO.NS":"532538","BAJFINANCE.NS":"500034",
    "WIPRO.NS":"507685","ONGC.NS":"500312","POWERGRID.NS":"532898",
    "NTPC.NS":"532555","TECHM.NS":"532755","BAJAJFINSV.NS":"532978",
    "HCLTECH.NS":"532281","TATAMOTORS.NS":"500570","ADANIENT.NS":"512599",
    "ADANIPORTS.NS":"532921","COALINDIA.NS":"533278","JSWSTEEL.NS":"500228",
    "TATASTEEL.NS":"500470","HEROMOTOCO.NS":"500182","DRREDDY.NS":"500124",
    "CIPLA.NS":"500087","APOLLOHOSP.NS":"508869","EICHERMOT.NS":"505200",
    "NESTLEIND.NS":"500790","SBILIFE.NS":"540719","HDFCLIFE.NS":"540777",
    "INDUSINDBK.NS":"532187","TATACONSUM.NS":"500800","HINDALCO.NS":"500440",
    "BPCL.NS":"500547","BRITANNIA.NS":"500825","BAJAJ-AUTO.NS":"532977",
    "ZOMATO.NS":"543320",
    # FIX: missing BSE codes — BSE filing scraper was skipping these tickers
    "M&M.NS":"500520","DIVISLAB.NS":"532488",
    "GRASIM.NS":"500300","SHREECEM.NS":"500387",
}

# ── 1.5  Moneycontrol symbol mapping ─────────────────────────────────────────
# Moneycontrol uses their own short symbols for RSS feeds
MONEYCONTROL_SYMBOLS = {
    "RELIANCE.NS": "RI",    "TCS.NS": "TCS",     "HDFCBANK.NS": "HDF01",
    "INFY.NS": "IT",        "ICICIBANK.NS": "ICICIBANK",
    "HINDUNILVR.NS": "HLL", "ITC.NS": "ITC",     "SBIN.NS": "SBI",
    "BHARTIARTL.NS": "BAL", "KOTAKBANK.NS": "KOTAKBANK",
    "LT.NS": "LT",          "AXISBANK.NS": "AXISBANK",
    "ASIANPAINT.NS": "APL", "MARUTI.NS": "MARUTI",
    "SUNPHARMA.NS": "SUNP", "TITAN.NS": "TITAN", "ULTRACEMCO.NS": "ULTRACEMCO",
    "BAJFINANCE.NS": "BAJFINANCE", "WIPRO.NS": "WIPRO", "ONGC.NS": "ONGC",
    "POWERGRID.NS": "POWERGRID",   "NTPC.NS": "NTPC",   "TECHM.NS": "TECHM",
    "BAJAJFINSV.NS": "BAJAJFINSV", "HCLTECH.NS": "HCLTECH",
    "TATAMOTORS.NS": "TATAMOTORS", "ADANIENT.NS": "ADANIENT",
    "ADANIPORTS.NS": "ADANIPORTS", "COALINDIA.NS": "COALINDIA",
    "JSWSTEEL.NS": "JSWSTEEL",     "TATASTEEL.NS": "TATASTEEL",
    "HEROMOTOCO.NS": "HEROMOTOCO", "DRREDDY.NS": "DRREDDY",
    "CIPLA.NS": "CIPLA",           "APOLLOHOSP.NS": "APOLLOHOSP",
    "EICHERMOT.NS": "EICHERMOT",   "NESTLEIND.NS": "NESTLEIND",
    "SBILIFE.NS": "SBILIFE",       "HDFCLIFE.NS": "HDFCLIFE",
    "INDUSINDBK.NS": "INDUSINDBK", "TATACONSUM.NS": "TATACONSUM",
    "HINDALCO.NS": "HINDALCO",     "BPCL.NS": "BPCL",
    "BRITANNIA.NS": "BRITANNIA",   "BAJAJ-AUTO.NS": "BAJAJAUTO",
    "ZOMATO.NS": "ZOMATO",
    # FIX: missing Moneycontrol symbols — RSS feed was not fetched for these
    "M&M.NS": "MahindraMahindra", "DIVISLAB.NS": "DIVISLAB",
    "GRASIM.NS": "GRASIM",        "SHREECEM.NS": "SHREECEM",
}

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/123.0.0.0 Safari/537.36",
]

def _ua(): return random.choice(UA_POOL)
def _session():
    s = requests.Session()
    s.headers.update({"User-Agent": _ua(), "Accept-Language": "en-IN,en;q=0.9"})
    return s
def _dedup_hash(title: str) -> str:
    return hashlib.md5(title.lower().strip().encode()).hexdigest()[:12]


# ── Date parsers ──────────────────────────────────────────────────────────────
def _date_from_entry(entry: dict) -> _date | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            ts = calendar.timegm(parsed)
            return datetime.utcfromtimestamp(ts).date()
        except Exception:
            pass
    raw = str(entry.get("published") or entry.get("updated") or "")
    for fmt in ["%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"]:
        try:
            return datetime.strptime(raw[:20], fmt).date()
        except Exception:
            continue
    return None

def _date_from_str(raw: str) -> _date | None:
    if not raw:
        return None
    raw = str(raw).strip()
    for fmt in ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y",
                "%d %B %Y", "%b %d %Y", "%Y%m%d"]:
        try:
            return datetime.strptime(raw[:20], fmt).date()
        except Exception:
            continue
    try:
        return _date.fromisoformat(raw[:10])
    except Exception:
        return None


# ── 1.7  Retry helper with exponential backoff ────────────────────────────────
def _fetch_with_retry(url: str, session: requests.Session,
                      retries: int = 3, base_delay: float = 2.0,
                      params: dict = None) -> requests.Response | None:
    """
    Retries a GET request with exponential backoff.
    Classifies errors:
      403 → likely IP block (NSE/BSE), warns about Playwright fallback
      429 → rate limit, waits longer
      5xx → server error, retries
      other → logs and skips
    """
    for attempt in range(retries):
        try:
            r = session.get(url, params=params, timeout=15)

            if r.status_code == 200:
                return r

            elif r.status_code == 403:
                log.warning(
                    f"  [retry] 403 Forbidden for {url[:60]}… "
                    f"(attempt {attempt+1}/{retries}) — "
                    f"IP may be blocked. Consider Playwright fallback."
                )
                if attempt == retries - 1:
                    log.warning(
                        "  [retry] All attempts blocked. "
                        "Install playwright: pip install playwright && playwright install chromium "
                        "Then use --use_playwright flag (coming in Phase 1.7b)"
                    )

            elif r.status_code == 429:
                wait = base_delay * (3 ** attempt) + random.uniform(2, 5)
                log.warning(f"  [retry] 429 Rate limit — waiting {wait:.1f}s")
                time.sleep(wait)
                continue

            elif r.status_code >= 500:
                log.warning(f"  [retry] HTTP {r.status_code} — server error, retrying")

            else:
                log.warning(f"  [retry] HTTP {r.status_code} for {url[:60]} — skipping")
                return None

        except requests.exceptions.ConnectionError as e:
            log.warning(f"  [retry] Connection error (attempt {attempt+1}): {e}")
        except requests.exceptions.Timeout:
            log.warning(f"  [retry] Timeout (attempt {attempt+1})")
        except Exception as e:
            log.warning(f"  [retry] Unexpected error: {e}")

        delay = base_delay * (2 ** attempt) + random.uniform(0.5, 2.0)
        log.info(f"  [retry] Waiting {delay:.1f}s before retry {attempt+2}…")
        time.sleep(delay)

    return None


# ── Source 1: Google News RSS ─────────────────────────────────────────────────
def scrape_google_news_rss(company_name: str, years: int) -> list[dict]:
    results = []
    cutoff  = _date.today() - timedelta(days=years * 365)
    queries = [
        f'"{company_name}" stock NSE India',
        f'"{company_name}" quarterly results earnings',
        f'"{company_name}" share price',
    ]
    for query in queries:
        url = (f"https://news.google.com/rss/search?"
               f"q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en")
        try:
            feed = feedparser.parse(url)
            n_ok = 0
            for entry in feed.entries:
                pub_date = _date_from_entry(entry)
                if pub_date is None or pub_date < cutoff:
                    continue
                title = entry.get("title", "").strip()
                title = re.sub(r"\s*-\s*[\w\s]{3,40}$", "", title).strip()
                if not title:
                    continue
                results.append({"date": pub_date.isoformat(),
                                 "title": title, "source": "google_news"})
                n_ok += 1
            log.info(f"    [Google RSS] fetched={len(feed.entries)} in_range={n_ok} | '{query[:45]}'")
            time.sleep(random.uniform(1.5, 2.5))
        except Exception as e:
            log.warning(f"    [Google RSS] error: {e}")
    return results


# ── Source 2: Yahoo Finance RSS ───────────────────────────────────────────────
def scrape_yahoo_rss(ticker: str) -> list[dict]:
    results = []
    url = f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=IN&lang=en-IN"
    try:
        feed = feedparser.parse(url)
        for entry in feed.entries:
            pub_date = _date_from_entry(entry)
            title    = entry.get("title", "").strip()
            if pub_date and title:
                results.append({"date": pub_date.isoformat(),
                                 "title": title, "source": "yahoo_rss"})
        log.info(f"    [Yahoo RSS] fetched={len(feed.entries)} kept={len(results)}")
        time.sleep(1.0)
    except Exception as e:
        log.warning(f"    [Yahoo RSS] {ticker}: {e}")
    return results


# ── Source 3: Economic Times RSS ──────────────────────────────────────────────
def scrape_et_rss(company_name: str, years: int) -> list[dict]:
    results = []
    cutoff  = _date.today() - timedelta(days=years * 365)
    keyword = company_name.split()[0].lower()
    urls = [
        f"https://economictimes.indiatimes.com/topic/{quote_plus(company_name)}/rss.cms",
        f"https://economictimes.indiatimes.com/markets/stocks/news/rss.cms",
        f"https://economictimes.indiatimes.com/markets/rss.cms",
    ]
    for url in urls:
        try:
            feed = feedparser.parse(url)
            n_ok = 0
            for entry in feed.entries:
                pub_date = _date_from_entry(entry)
                if pub_date is None or pub_date < cutoff:
                    continue
                title = entry.get("title", "").strip()
                if keyword not in title.lower() and company_name.split()[-1].lower() not in title.lower():
                    continue
                if title:
                    results.append({"date": pub_date.isoformat(),
                                     "title": title, "source": "economic_times"})
                    n_ok += 1
            log.info(f"    [ET] fetched={len(feed.entries)} relevant={n_ok} | {url.split('/')[-1]}")
            time.sleep(1.5)
        except Exception as e:
            log.warning(f"    [ET] {company_name}: {e}")
    return results


# ── Source 5 (NEW): Moneycontrol RSS ──────────────────────────────────────────
def scrape_moneycontrol_rss(ticker: str, company_name: str, years: int) -> list[dict]:
    """
    Moneycontrol is India's largest financial portal.
    Provides 2-3 years of company-specific news via RSS.
    Higher quality than Google News for Indian stocks — editorial, not aggregated.

    RSS URL pattern: https://www.moneycontrol.com/rss/MCrecentnews/{MC_SYMBOL}.xml
    Falls back to general markets RSS if company-specific feed unavailable.
    """
    results = []
    cutoff  = _date.today() - timedelta(days=years * 365)
    mc_sym  = MONEYCONTROL_SYMBOLS.get(ticker)
    keyword = company_name.split()[0].lower()

    urls_to_try = []

    # Company-specific feed (best quality)
    if mc_sym:
        urls_to_try.append(
            f"https://www.moneycontrol.com/rss/MCrecentnews/{mc_sym}.xml"
        )

    # Topic search feed
    urls_to_try.append(
        f"https://www.moneycontrol.com/rss/latestnews.xml"
    )

    # Markets general feed
    urls_to_try.append(
        "https://www.moneycontrol.com/rss/marketreports.xml"
    )

    for url in urls_to_try:
        try:
            feed = feedparser.parse(url)
            if not feed.entries:
                log.debug(f"    [MC] no entries at {url}")
                continue

            n_ok = 0
            for entry in feed.entries:
                pub_date = _date_from_entry(entry)
                if pub_date is None or pub_date < cutoff:
                    continue
                title = entry.get("title", "").strip()
                if not title:
                    continue

                # For general feeds, filter to company-relevant headlines
                is_company_specific = mc_sym and "MCrecentnews" in url
                if not is_company_specific:
                    title_lower = title.lower()
                    if (keyword not in title_lower and
                            company_name.split()[-1].lower() not in title_lower):
                        continue

                results.append({
                    "date":   pub_date.isoformat(),
                    "title":  title,
                    "source": "moneycontrol",
                })
                n_ok += 1

            log.info(
                f"    [MC] fetched={len(feed.entries)} relevant={n_ok} | "
                f"{url.split('/')[-1]}"
            )

            # Company-specific feed found and worked — no need for fallbacks
            if mc_sym and "MCrecentnews" in url and n_ok > 0:
                break

            time.sleep(random.uniform(1.0, 2.0))

        except Exception as e:
            log.warning(f"    [MC] {ticker}: {e}")

    log.info(f"    >> Moneycontrol: {len(results)} rows kept")
    return results


# ── Source 4: BSE Corporate Filings (with improved retry) ────────────────────
def scrape_bse_announcements(ticker: str, years: int) -> list[dict]:
    bse_code = BSE_CODES.get(ticker)
    if not bse_code:
        log.warning(f"    [BSE] No BSE code for {ticker}")
        return []

    results = []
    session = _session()
    cutoff  = _date.today() - timedelta(days=years * 365)

    # Warmup
    try:
        session.get("https://www.bseindia.com", timeout=10)
        time.sleep(random.uniform(1.0, 2.0))
    except Exception:
        pass

    session.headers.update({
        "Referer": "https://www.bseindia.com/corporates/ann.html",
        "Origin":  "https://www.bseindia.com",
        "Accept":  "application/json, text/plain, */*",
    })

    url = "https://api.bseindia.com/BseIndiaAPI/api/AnnGetData/w"
    params = {
        "strScrip":    bse_code,
        "strType":     "C",
        "strCat":      "-1",
        "strSearch":   "P",
        "strToDate":   _date.today().strftime("%Y%m%d"),
        "strPrevDate": cutoff.strftime("%Y%m%d"),
        "subcategory": "-1",
    }

    # 1.7: use improved retry helper
    r = _fetch_with_retry(url, session, retries=3, base_delay=2.0, params=params)
    if r is not None:
        try:
            data  = r.json()
            items = data.get("Table") or data.get("Table1") or data.get("data") or []
            for item in items:
                headline = (item.get("HEADLINE") or item.get("NEWSSUB") or
                            item.get("headline") or item.get("Desc") or "").strip()
                cat      = (item.get("CATEGORYNAME") or item.get("Category") or "").strip()
                date_raw = (item.get("NEWS_DT") or item.get("DissemDT") or
                            item.get("DISS_DT") or item.get("Date") or "")
                pub_date = _date_from_str(str(date_raw)[:10])
                if not headline or not pub_date or pub_date < cutoff:
                    continue
                full = f"{cat}: {headline}" if cat else headline
                results.append({"date": pub_date.isoformat(),
                                 "title": full, "source": "bse_filing"})
            log.info(f"    [BSE] parsed {len(results)} filings for {ticker}")
        except Exception as e:
            log.warning(f"    [BSE] JSON parse error for {ticker}: {e}")

    time.sleep(random.uniform(2.0, 3.0))
    return results


# ── Source 5: NSE Announcements (with improved retry) ────────────────────────
def scrape_nse_announcements(ticker: str, years: int) -> list[dict]:
    bare    = ticker.replace(".NS","").replace(".BO","")
    results = []
    session = _session()
    cutoff  = _date.today() - timedelta(days=years * 365)

    # Warmup — NSE requires two-step cookie acquisition
    try:
        r1 = session.get("https://www.nseindia.com", timeout=10)
        if r1.status_code == 403:
            log.warning(
                f"    [NSE] Main page returned 403 for {bare}. "
                "NSE is blocking this IP. "
                "Skipping NSE for this ticker. "
                "Consider using a residential proxy or Playwright."
            )
            return []
        time.sleep(random.uniform(1.5, 2.5))
        session.get(
            f"https://www.nseindia.com/get-quotes/equity?symbol={bare}",
            timeout=10
        )
        time.sleep(random.uniform(1.0, 1.5))
    except Exception as e:
        log.warning(f"    [NSE] warmup failed for {bare}: {e}")
        return []

    session.headers.update({
        "Referer":          f"https://www.nseindia.com/get-quotes/equity?symbol={bare}",
        "X-Requested-With": "XMLHttpRequest",
        "Accept":           "application/json",
    })

    # 1.7: use improved retry helper
    r = _fetch_with_retry(
        "https://www.nseindia.com/api/corp-info",
        session,
        retries=3,
        base_delay=3.0,
        params={"symbol": bare, "corpType": "announcements", "market": "equities"},
    )

    if r is not None:
        try:
            for item in (r.json().get("data") or []):
                subject  = (item.get("subject") or item.get("desc") or "").strip()
                pub_date = _date_from_str(str(item.get("an_dt") or item.get("bcast_dt") or "")[:10])
                if subject and pub_date and pub_date >= cutoff:
                    results.append({"date": pub_date.isoformat(),
                                     "title": subject, "source": "nse_filing"})
            log.info(f"    [NSE] {bare}: {len(results)} announcements")
        except Exception as e:
            log.warning(f"    [NSE] JSON parse error for {bare}: {e}")

    time.sleep(random.uniform(2.0, 3.0))
    return results


# ── FinBERT batch scorer ──────────────────────────────────────────────────────
class FinBERTScorer:
    def __init__(self):
        log.info("Loading FinBERT...")
        import torch, torch.nn.functional as F
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        self._torch = torch; self._F = F
        self._tok   = AutoTokenizer.from_pretrained("ProsusAI/finbert")
        self._model = AutoModelForSequenceClassification.from_pretrained("ProsusAI/finbert")
        self._model.eval()
        log.info("FinBERT ready.")

    def score_batch(self, texts: list[str], batch_size: int = 32) -> list[float]:
        scores = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i: i + batch_size]
            try:
                enc = self._tok(batch, return_tensors="pt", truncation=True,
                                max_length=128, padding=True)
                with self._torch.no_grad():
                    logits = self._model(**enc).logits
                probs = self._F.softmax(logits, dim=1).numpy()
                scores.extend((probs[:, 0] - probs[:, 1]).tolist())
            except Exception as e:
                log.warning(f"[FinBERT] batch error: {e}")
                scores.extend([0.0] * len(batch))
        return scores


# ── Per-ticker orchestrator ───────────────────────────────────────────────────
def collect_news_for_ticker(ticker: str, years: int,
                             raw_dir: Path, sources: list) -> pd.DataFrame:
    company  = TICKER_TO_NAME.get(ticker, ticker.replace(".NS",""))
    all_rows = []

    log.info(f"  Company: {company}")

    if "google" in sources:
        rows = scrape_google_news_rss(company, years)
        log.info(f"    >> Google: {len(rows)} rows kept")
        all_rows.extend(rows)

    if "yahoo" in sources:
        rows = scrape_yahoo_rss(ticker)
        log.info(f"    >> Yahoo:  {len(rows)} rows kept")
        all_rows.extend(rows)

    if "moneycontrol" in sources:
        rows = scrape_moneycontrol_rss(ticker, company, years)
        all_rows.extend(rows)

    if "et" in sources:
        rows = scrape_et_rss(company, years)
        log.info(f"    >> ET:     {len(rows)} rows kept")
        all_rows.extend(rows)

    if "bse" in sources:
        rows = scrape_bse_announcements(ticker, years)
        log.info(f"    >> BSE:    {len(rows)} rows kept")
        all_rows.extend(rows)

    if "nse" in sources:
        rows = scrape_nse_announcements(ticker, years)
        log.info(f"    >> NSE:    {len(rows)} rows kept")
        all_rows.extend(rows)

    log.info(f"  Total before dedup: {len(all_rows)}")

    if not all_rows:
        log.warning(f"  No news for {ticker}")
        return pd.DataFrame(columns=["date","title","source","hash"])

    df = pd.DataFrame(all_rows)
    df = df[df["title"].str.strip().str.len() > 5]
    df = df[df["date"].notna() & (df["date"] != "")]
    df["hash"] = df["title"].apply(_dedup_hash)
    df = df.drop_duplicates(subset="hash").reset_index(drop=True)
    df = df.sort_values("date", ascending=False)

    out = raw_dir / f"{ticker.replace('.','_')}_news_raw.csv"
    df.to_csv(out, index=False)
    log.info(f"  Saved {len(df)} unique headlines → {out}")
    return df


def score_and_aggregate(ticker: str, df_raw: pd.DataFrame,
                         scorer: FinBERTScorer, scored_dir: Path) -> pd.DataFrame:
    if df_raw.empty:
        return pd.DataFrame(columns=[
            "date", "ticker", "sentiment", "news_count", "n_articles",
            "has_news", "sources", "news_titles",
        ])

    log.info(f"  Scoring {len(df_raw)} headlines with FinBERT...")
    df = df_raw.copy()
    df["ticker"] = ticker
    df["date"]   = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date", "title"])
    df["sentiment_score"] = scorer.score_batch(df["title"].tolist())
    df["hash"] = df.get("hash", df["title"].apply(_dedup_hash))
    df = df[["date", "ticker", "title", "source", "hash", "sentiment_score"]]

    out = scored_dir / f"{ticker.replace('.','_')}_news_scored.csv"
    df.to_csv(out, index=False)

    daily = df.groupby("date").agg(
        sentiment  =("sentiment_score", "mean"),
        news_count =("sentiment_score", "count"),
        sources    =("source", lambda x: ",".join(sorted(set(x)))),
        news_titles=("title", lambda x: " || ".join(str(v) for v in x if str(v).strip())),
    ).reset_index()
    daily["ticker"]     = ticker
    daily["has_news"]   = 1
    daily["n_articles"] = daily["news_count"]

    log.info(
        f"  Daily coverage: {len(daily)} days | "
        f"mean={daily['sentiment'].mean():.3f} | "
        f"avg_articles={daily['news_count'].mean():.1f}"
    )
    return daily[[
        "date", "ticker", "sentiment", "news_count", "n_articles",
        "has_news", "sources", "news_titles",
    ]]


def aggregate_without_scoring(ticker: str, df_raw: pd.DataFrame) -> pd.DataFrame:
    if df_raw.empty:
        return pd.DataFrame(columns=[
            "date", "ticker", "sentiment", "news_count", "n_articles",
            "has_news", "sources", "news_titles",
        ])

    df = df_raw.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"])
    if df.empty:
        return pd.DataFrame(columns=[
            "date", "ticker", "sentiment", "news_count", "n_articles",
            "has_news", "sources", "news_titles",
        ])

    daily = df.groupby("date").agg(
        news_count=("title", "count"),
        sources=("source", lambda x: ",".join(sorted(set(x)))),
        news_titles=("title", lambda x: " || ".join(str(v) for v in x if str(v).strip())),
    ).reset_index()
    daily["sentiment"]  = 0.0
    daily["ticker"]     = ticker
    daily["has_news"]   = 1
    daily["n_articles"] = daily["news_count"]
    return daily[[
        "date", "ticker", "sentiment", "news_count", "n_articles",
        "has_news", "sources", "news_titles",
    ]]


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tickers",    nargs="+", default=None)
    parser.add_argument("--years",      type=int,  default=3)
    parser.add_argument("--source",     type=str,  default="all")
    parser.add_argument("--delay",      type=float,default=3.0)
    parser.add_argument("--no_finbert", action="store_true",
                        help="Collect headlines without FinBERT scoring")
    args = parser.parse_args()

    # Updated default source list — moneycontrol added
    if args.source == "all":
        sources = ["google", "yahoo", "moneycontrol", "bse", "nse", "et"]
    else:
        sources = [s.strip() for s in args.source.split(",")]

    log.info(f"Sources: {sources} | Years: {args.years}")

    universe = args.tickers or NIFTY_50
    log.info(f"Tickers: {len(universe)}")

    raw_dir    = Path("data/news/raw");    raw_dir.mkdir(parents=True, exist_ok=True)
    scored_dir = Path("data/news/scored"); scored_dir.mkdir(parents=True, exist_ok=True)

    scorer    = None if args.no_finbert else FinBERTScorer()
    all_daily = []

    for i, ticker in enumerate(universe):
        log.info(f"\n[{i+1}/{len(universe)}] {ticker}")
        try:
            df_raw = collect_news_for_ticker(ticker, args.years, raw_dir, sources)
            if args.no_finbert:
                daily = aggregate_without_scoring(ticker, df_raw)
            else:
                daily = score_and_aggregate(ticker, df_raw, scorer, scored_dir)
            if not daily.empty:
                all_daily.append(daily)
        except Exception as e:
            log.error(f"  Failed {ticker}: {e}", exc_info=True)
        time.sleep(args.delay + random.uniform(0, 1.5))

    if not all_daily:
        log.error("No news data at all — check network and sources.")
        return

    merged = pd.concat(all_daily, ignore_index=True).sort_values(["ticker","date"])
    # Keep all rows — including has_news=0 from future joins
    # (aggregate functions above only produce has_news=1 rows here, which is correct)
    out = Path("data/news/sentiment_daily.csv")

    # 1.6: Add scored_at timestamp column
    merged["scored_at"] = datetime.now().isoformat()

    merged.to_csv(out, index=False)

    log.info(f"\n{'='*55}")
    log.info(f"Total daily rows  : {len(merged):,}")
    log.info(f"Tickers covered   : {merged['ticker'].nunique()}")
    log.info(f"Date range        : {merged['date'].min()} → {merged['date'].max()}")
    log.info(f"Avg articles/day  : {merged['news_count'].mean():.1f}")
    if not args.no_finbert:
        log.info(f"Sentiment mean    : {merged['sentiment'].mean():.4f}")
    log.info(f"scored_at         : {merged['scored_at'].iloc[0]}")
    log.info(f"{'='*55}")
    log.info(f"Saved → {out}")
    log.info("Done. Now run: python collect_train.py")


if __name__ == "__main__":
    main()