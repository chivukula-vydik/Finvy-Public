# Architecture

This document describes how Finvy is put together: the services, what each one owns, how a request moves through the system, and why it was built this way.

- [System overview](#system-overview)
- [Service boundaries](#service-boundaries)
- [Components](#components)
  - [Frontend](#frontend-react-spa)
  - [Backend API](#backend-api-fastapi)
  - [AI engine](#ai-engine-flask)
- [Data model](#data-model)
- [Request flows](#request-flows)
  - [(a) Placing an order](#a-placing-an-order)
  - [(b) A conditional order triggering](#b-a-conditional-order-triggering)
  - [(c) An agent chat request](#c-an-agent-chat-request)
  - [(d) A RAG query](#d-a-rag-query)
  - [(e) Running an AI analysis](#e-running-an-ai-analysis)
- [Design decisions and trade-offs](#design-decisions-and-trade-offs)
- [Known limitations](#known-limitations)

## System overview

[![System detailed diagram](images/architecture/02-system-detailed.png)](images/architecture/02-system-detailed.svg)

nginx is the only component with a published port. The backend, the AI engine and Qdrant can only be reached on the internal Compose network.

## Service boundaries

| Service | Code | Owns | Talks to |
|---|---|---|---|
| **frontend** | `src/`, `nginx.conf`, `Dockerfile.frontend` | UI state, the session token in `localStorage`, routing (`/home`, `/profile/...`), market-hours polling | backend only, through `/api` |
| **backend** | `backend/main.py`, `backend/api/`, `backend/rag/` | Users, sessions, profiles, settings, holdings, orders, wallet, watchlist, trading factors. Business rules, auth checks, the order bot, RAG ingestion and chat, the agent | SQLite, ai-engine, Qdrant, Gemini, Yahoo Finance, NewsAPI, Google OAuth, SMTP, Fast2SMS |
| **ai-engine** | `backend/ai_engine.py`, `backend/ml/` | Heavy models (FinBERT, FinvyModel inference), news fetching and scoring, fundamentals, CPI, the RLHF buffer | Yahoo Finance, NewsAPI, NSE and RBI pages |
| **qdrant** | `qdrant/qdrant` image | Vector storage for RAG chunks | (none) |

The AI engine is stateless from the backend's point of view. It never touches the database. It returns JSON, and the backend decides what to save.

## Components

### Frontend (React SPA)

[![Component frontend diagram](images/architecture/03-component-frontend.png)](images/architecture/03-component-frontend.svg)

### Backend API (FastAPI)

[![Component backend api diagram](images/architecture/04-component-backend-api.png)](images/architecture/04-component-backend-api.svg)

### AI engine (Flask)

[![Component ai engine diagram](images/architecture/05-component-ai-engine.png)](images/architecture/05-component-ai-engine.svg)

## Data model

All tables live in one SQLite file. They are created by `Base.metadata.create_all` at startup, with a few `ALTER TABLE` and `CREATE TABLE` migrations for older databases.

[![Data model diagram](images/architecture/06-data-model.png)](images/architecture/06-data-model.svg)

`CONDITIONAL_ORDERS` doubles as the trade history. Manual buys and sells, chat trades and bot trades are written there as already-`triggered` `market_buy` and `market_sell` rows, which the Trade History panel reads with `status=all`.

## Request flows

### (a) Placing an order

A user creates a stop-loss from a stock card. Conditional orders are stored, not executed. Execution happens later in the order bot.

[![Sequence place order diagram](images/architecture/seq-place-order.png)](images/architecture/seq-place-order.svg)

Immediate trades work the same way, through `/api/portfolio/{email}/buy-more` and `/sell`. They update `stocks` straight away and log a `market_buy` or `market_sell` row. Every path that changes a holding goes through `_buy_into_holding` / `_sell_from_holding`, which track `wallet_qty` (shares the wallet paid for) so that sales only credit the wallet for those shares.

### (b) A conditional order triggering

The order bot is a daemon thread started when `main.py` is imported (`api/trading.py: _check_and_execute_orders`). It sleeps 120 seconds between passes and skips Saturdays and Sundays (IST). APScheduler appears in older requirement files but is not used.

Each pass has two parts:

1. **Factor-driven auto-trading** for users whose `trading_configs.is_configured` is true. Each ticker's factors are evaluated against the live price and RSI-14.
2. **Conditional orders** in `active` status.

[![Sequence order bot diagram](images/architecture/seq-order-bot.png)](images/architecture/seq-order-bot.svg)

Fills use the price seen at check time. There is no slippage model, although the auto-trading wallet check includes a 2% buffer.

### (c) An agent chat request

The agent (`backend/rag/agent.py`) is a single Gemini call that classifies the message into an intent, followed by deterministic Python that carries it out. It is not a multi-step tool-calling loop.

[![Sequence agent chat diagram](images/architecture/seq-agent-chat.png)](images/architecture/seq-agent-chat.svg)

### (d) A RAG query

[![Sequence rag query diagram](images/architecture/seq-rag-query.png)](images/architecture/seq-rag-query.svg)

Ingestion (scrape, chunk, embed, upsert) is covered in [RAG_AND_AGENT.md](RAG_AND_AGENT.md).

### (e) Running an AI analysis

[![Sequence ai analysis diagram](images/architecture/seq-ai-analysis.png)](images/architecture/seq-ai-analysis.svg)

## Design decisions and trade-offs

**SQLite as the only database.** Zero setup: one file, one Docker volume, nothing to provision. For a single-node paper-trading app with modest write volume this is enough, and SQLAlchemy keeps a Postgres move cheap (`DATABASE_URL` is already configurable). The cost is that writers serialise. The order bot uses `BEGIN IMMEDIATE` for wallet updates to avoid lost updates, and scaling to many API workers would need a server database.

**A separate Flask AI engine.** FinBERT and PyTorch are large, slow to load and memory-heavy. Keeping them out of the API process means the API restarts quickly, the heavy image can be rebuilt or scaled on its own, and a model crash cannot take down auth or trading. The cost is an extra network hop, and two copies of some helpers (index fetching exists in both). The backend falls back to its own index fetch if the engine is down.

**One Qdrant collection per ticker per day** (`{ticker}_{YYYY_MM_DD}`). News is time-sensitive, so a fresh daily namespace keeps yesterday's stories from outranking today's, makes "is there context for today?" a single `points_count` lookup, and lets old days be dropped by deleting whole collections. The trade-offs: collections pile up unless pruned (no cleanup job exists), history is not searchable across days, and the in-memory BM25 cache is keyed the same way, so hybrid retrieval is lost after a restart until the ticker is ingested again.

**Opaque session tokens instead of JWTs.** A random 32-byte token is returned to the client and only its SHA-256 hash is stored. Revocation is a database flag, which makes the device list and "sign out other devices" simple. Every authenticated request costs a database lookup, which is fine at this scale.

**The order bot as a thread inside the API.** Simple to deploy, with no broker or worker container. The trade-off is that running several API workers would run several bots, and restarts pause order checking. A separate worker is on the roadmap.

**Intent classification instead of a tool-calling agent.** One LLM call followed by deterministic code is cheaper, faster and easier to reason about for money-moving actions than an open-ended agent loop. The price is flexibility: one action per message, and no multi-step plans.

**Uncertainty-first predictions.** The model predicts quantiles (q10 to q90) and averages 20 MC-dropout passes, so the UI shows a range and not a single number. This is more honest for noisy daily returns.

## Known limitations

- **The order bot ignores market hours and NSE holidays.** It only skips weekends.
- **No pruning of Qdrant collections.** One collection per analysed ticker per day accumulates.
- **The BM25 cache is per process and in memory.**
- **The AI engine's news summary** calls Vertex AI with a placeholder project ID and always uses its rule-based fallback.
- **The agent's buy and sell** do not check `authorized_tickers` or `max_concurrent_trades`, unlike the order bot.
- **External data is unofficial and rate-limited.** Yahoo Finance and NSE endpoints may block cloud IPs.
