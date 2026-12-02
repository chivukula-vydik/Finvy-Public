<div align="center">

<img src="docs/images/finvy-wordmark.png" alt="FINVY: Live Market Intelligence" width="380" />

**AI-assisted virtual trading for Indian equities: paper-trade Nifty 50 stocks with LSTM price ranges, FinBERT news sentiment and a chat agent that can place orders for you.**

[![CI](https://github.com/chivukula-vydik/finvy-public/actions/workflows/ci.yml/badge.svg)](https://github.com/chivukula-vydik/finvy-public/actions/workflows/ci.yml)
[![Total commits](https://img.shields.io/github/commit-activity/t/chivukula-vydik/finvy-public)](https://github.com/chivukula-vydik/finvy-public/commits)
[![Commit activity](https://img.shields.io/github/commit-activity/m/chivukula-vydik/finvy-public)](https://github.com/chivukula-vydik/finvy-public/graphs/commit-activity)
[![Last commit](https://img.shields.io/github/last-commit/chivukula-vydik/finvy-public)](https://github.com/chivukula-vydik/finvy-public/commits)
[![Repo size](https://img.shields.io/github/repo-size/chivukula-vydik/finvy-public)](https://github.com/chivukula-vydik/finvy-public)
[![Stars](https://img.shields.io/github/stars/chivukula-vydik/finvy-public?style=flat)](https://github.com/chivukula-vydik/finvy-public/stargazers)
[![Forks](https://img.shields.io/github/forks/chivukula-vydik/finvy-public?style=flat)](https://github.com/chivukula-vydik/finvy-public/network/members)
[![Open issues](https://img.shields.io/github/issues/chivukula-vydik/finvy-public)](https://github.com/chivukula-vydik/finvy-public/issues)
[![License: MIT](https://img.shields.io/github/license/chivukula-vydik/finvy-public)](LICENSE)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?logo=flask&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?logo=typescript&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-EE4C2C?logo=pytorch&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-DC244C?logo=qdrant&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)

</div>

> [!WARNING]
> **Virtual (paper) trading only. Not financial advice.**
> Finvy never connects to a broker and never moves real money. Every balance, order and position is simulated in a local database. Model outputs, sentiment scores and chat answers are experimental and can be wrong. Do not use them to make real investment decisions.

---

## Table of contents

- [Overview](#overview)
- [Key features](#key-features)
- [Screenshots](#screenshots)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Environment variables](#environment-variables)
- [API overview](#api-overview)
- [Project structure](#project-structure)
- [Documentation](#documentation)
- [Known limitations](#known-limitations)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Acknowledgements](#acknowledgements)

## Overview

Finvy is a web app for practising trading on Indian equities (NSE and BSE tickers, with the ML model and market overview scoped to the Nifty 50). You fund a virtual wallet, build a portfolio and watchlist, and get an AI read on each stock: news sentiment, a multi-horizon price range with uncertainty bands, risk metrics and a chat assistant grounded in recent news.

**Who it is for**

- Beginners who want to learn how orders, stop-losses and position sizing work without risking money.
- Developers and students interested in a working, end-to-end example of applied ML in finance: time-series models, transformer sentiment, retrieval-augmented generation and an LLM agent wired into a real app.

**The problem it addresses.** Most paper-trading tools show prices and nothing else, while most "AI stock" tools give a single opaque number. Finvy puts both in one place and shows its uncertainty: price predictions come as ranges (worst, base and best case), chat answers cite their sources, and you can tell the model when it was wrong.

## Key features

| Area | What it does |
|---|---|
| **Portfolio** | Add holdings, buy more (average price is recomputed), sell partially or fully with P&L, and see a 30-day price history and a comparison against the Nifty 50. |
| **Watchlist** | Track tickers you do not hold, with live price and RSI, and run an AI analysis on any of them. |
| **Virtual wallet** | Set a starting balance in a setup wizard. Trades made by the agent and the background order bot debit and credit this wallet. |
| **Conditional orders** | `stop_loss`, `target_sell` and `limit_buy` orders, including one-cancels-the-other (OCO) brackets. A background worker checks them every 120 seconds and fills them at the live price. |
| **Rule-based auto-trading** | Per-ticker factors (RSI thresholds, limit prices, take-profit and stop-loss percentages, minimum AI confidence, position sizing by fixed quantity, fixed amount or wallet percentage) that the order bot acts on, plus a weekly review prompt. |
| **Price ranges** | A PyTorch LSTM and Transformer model outputs 10th to 90th percentile returns, averaged over 20 Monte Carlo dropout passes. The app shows EOD and 1-week ranges; the 80% bands are split-conformal calibrated (79% test coverage). A 20-day head is trained but not displayed. See [Known limitations](#known-limitations). |
| **News sentiment** | FinBERT (`ProsusAI/finbert`) scores each headline. The scores feed the stock card, the summary and the RAG context. |
| **"What do you know?" predictions** | Type in a piece of news you know about. Gemini scores its sentiment, with a keyword fallback, and Finvy shows how it might move the price. |
| **RAG news chat** | Per-ticker chat over freshly scraped articles, analyst views, technicals and macro context. Retrieval is hybrid (dense vectors plus BM25), Gemini writes the answer, and the sources are cited. |
| **Agentic chat** | The same chat box understands trade requests ("buy 5 shares", "set a stop loss at 2200", "show my orders") and executes them against your virtual account. |
| **Market overview** | Live NIFTY 50, SENSEX and BANK NIFTY with intraday sparklines, top 5 gainers and losers in the Nifty 50, and an IST-aware market open or closed indicator. |
| **Risk metrics** | Beta against the Nifty 50, RSI-14, an annualised Sharpe proxy, and a composite "AI confidence" score. |
| **Volume pressure** | A buy and sell pressure bar from recent candle direction, plus a `/api/pressure` endpoint that blends candle volume, distance from VWAP and position in the day's range. |
| **Feedback loop (RLHF)** | Rate the EOD prediction as too high, fair or too low. The server weights the feedback, and every 16 samples the fusion head is nudged a quarter of the predicted IQR in the indicated direction ("fair" anchors it). |
| **Authentication** | Email and password, email OTP, phone OTP (India, via Fast2SMS), Google OAuth, and multi-device sessions you can revoke. |
| **PWA** | Installable on desktop and mobile through `vite-plugin-pwa`, with network-first caching for API calls. |

## Screenshots

<table>
<tr>
<td colspan="2" align="center"><b>Dashboard</b>: live indices, active orders, net worth over time and portfolio cards with AI targets<br/><img src="docs/images/screenshots/dashboard.png" alt="Finvy dashboard" /></td>
</tr>
<tr>
<td width="50%" align="center"><b>Stock detail</b>: sentiment signal, news summary, EOD and 1-week price ranges, performance log<br/><img src="docs/images/screenshots/stock-detail.png" alt="Stock detail view" /></td>
<td width="50%" align="center"><b>Watchlist and market overview</b>: RSI, quick analysis, top Nifty 50 gainers and losers<br/><img src="docs/images/screenshots/watchlist.png" alt="Watchlist and market overview" /></td>
</tr>
<tr>
<td colspan="2" align="center"><b>Landing page</b><br/><img src="docs/images/screenshots/landing.png" alt="Landing page" /></td>
</tr>
</table>

<sub>Screenshots use a demo account with virtual money. Prices are live market data at capture time.</sub>

> [!NOTE]
> **TODO:** add an agent-chat demo GIF at `docs/images/agent-chat.gif` (needs a Gemini API key to record).

## Architecture

Finvy runs as four containers. nginx in the frontend container is the only service with a published port. It serves the built React app and proxies `/api/*` to FastAPI. Everything else talks over the internal Compose network.

[![System overview diagram](docs/images/architecture/01-system-overview.png)](docs/images/architecture/01-system-overview.svg)

### Component diagrams

Click any diagram for the full-size SVG.

<table>
<tr>
<td align="center" width="33%"><a href="docs/images/architecture/02-system-detailed.svg"><img src="docs/images/architecture/02-system-detailed.png" alt="Whole system (detailed)" /></a><br/><b>Whole system (detailed)</b><br/><sub><a href="docs/ARCHITECTURE.md#system-overview">ARCHITECTURE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/03-component-frontend.svg"><img src="docs/images/architecture/03-component-frontend.png" alt="Frontend components" /></a><br/><b>Frontend components</b><br/><sub><a href="docs/ARCHITECTURE.md#frontend-react-spa">ARCHITECTURE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/04-component-backend-api.svg"><img src="docs/images/architecture/04-component-backend-api.png" alt="Backend API (FastAPI)" /></a><br/><b>Backend API (FastAPI)</b><br/><sub><a href="docs/ARCHITECTURE.md#backend-api-fastapi">ARCHITECTURE.md</a></sub></td>
</tr>
<tr>
<td align="center" width="33%"><a href="docs/images/architecture/05-component-ai-engine.svg"><img src="docs/images/architecture/05-component-ai-engine.png" alt="AI engine (Flask)" /></a><br/><b>AI engine (Flask)</b><br/><sub><a href="docs/ARCHITECTURE.md#ai-engine-flask">ARCHITECTURE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/seq-order-bot.svg"><img src="docs/images/architecture/seq-order-bot.png" alt="Order bot" /></a><br/><b>Order bot</b><br/><sub><a href="docs/ARCHITECTURE.md#b-a-conditional-order-triggering">ARCHITECTURE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/06-data-model.svg"><img src="docs/images/architecture/06-data-model.png" alt="Data model" /></a><br/><b>Data model</b><br/><sub><a href="docs/ARCHITECTURE.md#data-model">ARCHITECTURE.md</a></sub></td>
</tr>
<tr>
<td align="center" width="33%"><a href="docs/images/architecture/07-ml-pipeline.svg"><img src="docs/images/architecture/07-ml-pipeline.png" alt="ML pipeline" /></a><br/><b>ML pipeline</b><br/><sub><a href="docs/ML_PIPELINE.md#pipeline-overview">ML_PIPELINE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/08-ml-model-architecture.svg"><img src="docs/images/architecture/08-ml-model-architecture.png" alt="LSTM + Transformer model" /></a><br/><b>LSTM + Transformer model</b><br/><sub><a href="docs/ML_PIPELINE.md#model-architecture">ML_PIPELINE.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/09-rag-components.svg"><img src="docs/images/architecture/09-rag-components.png" alt="RAG pipeline" /></a><br/><b>RAG pipeline</b><br/><sub><a href="docs/RAG_AND_AGENT.md#components">RAG_AND_AGENT.md</a></sub></td>
</tr>
<tr>
<td align="center" width="33%"><a href="docs/images/architecture/10-agent-intents.svg"><img src="docs/images/architecture/10-agent-intents.png" alt="Trading agent" /></a><br/><b>Trading agent</b><br/><sub><a href="docs/RAG_AND_AGENT.md#the-agent">RAG_AND_AGENT.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/11-auth-overview.svg"><img src="docs/images/architecture/11-auth-overview.png" alt="Authentication" /></a><br/><b>Authentication</b><br/><sub><a href="docs/AUTH.md#overview">AUTH.md</a></sub></td>
<td align="center" width="33%"><a href="docs/images/architecture/12-deployment-topology.svg"><img src="docs/images/architecture/12-deployment-topology.png" alt="Deployment" /></a><br/><b>Deployment</b><br/><sub><a href="docs/DEPLOYMENT.md#topology">DEPLOYMENT.md</a></sub></td>
</tr>
</table>

**Request flows:** [placing an order](docs/images/architecture/seq-place-order.png) · [order bot](docs/images/architecture/seq-order-bot.png) · [agent chat](docs/images/architecture/seq-agent-chat.png) · [RAG query](docs/images/architecture/seq-rag-query.png) · [AI analysis](docs/images/architecture/seq-ai-analysis.png) · [RLHF loop](docs/images/architecture/seq-rlhf-loop.png) · [email OTP](docs/images/architecture/seq-auth-email-otp.png) · [Google OAuth](docs/images/architecture/seq-auth-google-oauth.png)

Detailed request flows, sequence diagrams and design trade-offs are in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Tech stack

| Layer | Technologies |
|---|---|
| Frontend | React 19, TypeScript 5.9, Vite 7, Tailwind CSS 4, Recharts, lucide-react, axios, react-markdown, vite-plugin-pwa |
| Web server | nginx (static files and `/api` reverse proxy) |
| API | FastAPI, Uvicorn, SQLAlchemy 2, Pydantic, httpx |
| Database | SQLite (one file, kept on a Docker volume) |
| AI engine | Flask, PyTorch, Hugging Face Transformers (`ProsusAI/finbert`) |
| Price model | Custom PyTorch model: bidirectional LSTM, a Transformer over tabular features, quantile heads, MC-dropout |
| RAG and agent | LangChain, Qdrant, Gemini embeddings (`gemini-embedding-001`, 768-d), Gemini 2.0 and 2.5 Flash, BM25 (`rank-bm25`) |
| Market data | yfinance (Yahoo Finance), NSE public JSON endpoints, NewsAPI, Moneycontrol and Economic Times pages |
| Infrastructure | Docker Compose (4 services), GitHub Actions CI |

## Quick start

### Prerequisites

- Docker with Docker Compose v2 (for the one-command setup), **or**
- Python 3.11, Node.js 20 and npm (for local development)
- A [Gemini API key](https://aistudio.google.com/app/apikey) for chat and agent features. Everything else is optional.

### Option A: Docker Compose (recommended)

```bash
git clone https://github.com/chivukula-vydik/finvy-public.git
cd finvy-public
cp .env.example .env          # then set GEMINI_API_KEY at minimum
docker compose up --build -d
```

Open **http://localhost**. The first start takes a few minutes: the images install PyTorch (CPU build), and the AI engine downloads FinBERT from Hugging Face on boot.

```bash
docker compose logs -f backend ai-engine   # watch startup
docker compose down                        # stop (data volumes are kept)
docker compose down -v                     # stop and delete the database and vectors
```

Without SMTP settings, email OTP codes are printed in the backend log (`docker compose logs backend | grep OTP`).

### Option B: Local development

Run each service in its own terminal from the repository root.

**1. Qdrant** (needed only for RAG chat):

```bash
docker run -p 6333:6333 qdrant/qdrant
```

**2. AI engine (Flask, port 5000):**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirementsml.txt
python ai_engine.py
```

**3. API (FastAPI, port 8000):**

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Interactive API docs are at **http://localhost:8000/docs**.

**4. Frontend (Vite, port 5173):**

```bash
npm ci --legacy-peer-deps
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to `http://localhost:8000`.

**Run the checks** that CI runs:

```bash
npm run lint && npm run build
cd backend && python -m pytest tests/test_auth_guard.py tests/test_sessions.py tests/test_settings.py tests/test_trading.py
```

## Environment variables

Copy [`.env.example`](.env.example) to `.env` in the repository root. Docker Compose and the backend (through `python-dotenv`) both read it.

| Variable | Purpose | Required | Example |
|---|---|---|---|
| `GEMINI_API_KEY` | Gemini for RAG answers, embeddings, agent intent and insider-news sentiment | For chat and agent | `AIza...` |
| `NEWS_API_KEY` | NewsAPI.org articles for analysis and RAG ingestion | Optional | `abc123...` |
| `QDRANT_CLOUD_URL` | Qdrant endpoint (Compose sets `http://qdrant:6333`) | For RAG chat | `http://localhost:6333` |
| `QDRANT_API_KEY` | Qdrant Cloud API key (leave empty for a local Qdrant) | Optional | |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID | For Google sign-in | `1234-abc.apps.googleusercontent.com` |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret | For Google sign-in | `GOCSPX-...` |
| `GOOGLE_REDIRECT_URI` | OAuth callback URL registered with Google | For Google sign-in | `http://localhost/api/auth/google/callback` |
| `STATE_SECRET` | HMAC key that signs the OAuth `state` (falls back to `SESSION_SECRET`) | Recommended | long random string |
| `SMTP_HOST` / `SMTP_PORT` | SMTP server for email OTPs | Optional | `smtp.gmail.com` / `587` |
| `SMTP_USER` / `SMTP_PASS` | SMTP login (a Gmail App Password works) | Optional | `you@example.com` |
| `FAST2SMS_KEY` | Fast2SMS API key for phone OTPs | Optional | |
| `FRONTEND_URL` | Where OAuth redirects after login, also added to CORS | Optional | `http://localhost:5173` |
| `AI_ENGINE_URL` | Where FastAPI reaches the Flask engine | Optional | `http://127.0.0.1:5000` |
| `DATABASE_URL` | SQLAlchemy URL | Optional | `sqlite:///./finvy.db` |
| `STOOQ_APIKEY` | Stooq price source for `collect_train.py` (training only) | Optional | |

Without the optional keys, the app still runs. OTPs are printed to the log, Google sign-in returns 503, and analysis uses Yahoo Finance news only.

## API overview

All routes are served by FastAPI under `/api`. Run the backend locally and open **http://localhost:8000/docs** for the interactive OpenAPI docs. In Docker, port 8000 is internal only (see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)).

Routes marked 🔒 need an `Authorization: Bearer <session token>` header. Routes with `{email}` in the path also require that the token belongs to that email.

<details>
<summary><b>Auth and account</b></summary>

| Method | Path | Description |
|---|---|---|
| POST | `/api/login` | Email and password login, returns a session token. New accounts are created through OTP + `set-password` |
| POST | `/api/auth/send-otp` | Email a 6-digit code |
| POST | `/api/auth/verify-otp` | Verify the code; returns a token for existing users |
| POST | `/api/auth/set-password` | Set a password (needs a just-verified OTP or a matching session) |
| POST | `/api/auth/send-phone-otp` | Send an SMS code to an Indian mobile number |
| POST | `/api/auth/verify-phone-otp` | Verify the SMS code |
| GET | `/api/auth/google/login` | Start Google OAuth |
| GET | `/api/auth/google/callback` | OAuth callback; redirects to the frontend with a token |
| GET | `/api/auth/google/status` | Whether Google OAuth is configured |
| GET | `/api/auth/me` 🔒 | Current user, profile summary and settings |
| GET | `/api/auth/sessions` 🔒 | List devices and sessions |
| DELETE | `/api/auth/sessions/{id}` 🔒 | Revoke one session |
| POST | `/api/auth/sessions/revoke-others` 🔒 | Sign out every other device |
| POST | `/api/auth/logout` 🔒 | Revoke the current session |
| POST | `/api/auth/profile` 🔒 | Save onboarding and profile fields |
| GET | `/api/auth/profile/{email}` 🔒 | Read the profile |
| POST | `/api/auth/profile/verify-phone` 🔒 | Mark a phone number as verified |
| POST | `/api/auth/delete-account` 🔒 | Delete the account (password re-check) |
| GET, PUT | `/api/settings` 🔒 | Language, theme, number format and notification settings |

</details>

<details>
<summary><b>Portfolio, orders, wallet and watchlist</b></summary>

| Method | Path | Description |
|---|---|---|
| GET | `/api/portfolio/{email}` 🔒 | Holdings with live price, risk metrics and predictions |
| POST | `/api/portfolio/{email}/add` 🔒 | Add a holding (merges into an existing one) |
| POST | `/api/portfolio/{email}/buy-more` 🔒 | Buy more and log a `market_buy` |
| POST | `/api/portfolio/{email}/sell` 🔒 | Sell part or all of a holding, returns P&L |
| DELETE | `/api/portfolio/{email}/remove/{stock_id}` 🔒 | Remove a holding |
| POST | `/api/portfolio/{email}/analyze/{stock_id}` 🔒 | Run AI analysis (30-minute cooldown), then RAG ingestion in the background |
| POST | `/api/portfolio/{email}/insider-prediction/{stock_id}` 🔒 | Score user-supplied news and project its price impact |
| POST | `/api/orders/{email}/create` 🔒 | Create a `stop_loss`, `target_sell` or `limit_buy`, with an optional OCO pair |
| GET | `/api/orders/{email}?status=active` 🔒 | List orders (`active`, `triggered`, `cancelled` or `all`) |
| DELETE | `/api/orders/{email}/{order_id}` 🔒 | Cancel an order and its OCO sibling |
| GET | `/api/trading-config/{email}` 🔒 | Auto-trading configuration |
| POST | `/api/trading-config/{email}/setup` 🔒 | Set the wallet and max concurrent trades, and accept the terms |
| GET, PUT | `/api/trading-config/{email}/factors/{ticker}` 🔒 | Per-ticker trading factors |
| POST | `/api/trading-config/{email}/dismiss-review` 🔒 | Snooze the weekly review |
| GET, PUT | `/api/wallet/{email}` 🔒 | Read or set the virtual cash balance |
| GET, POST | `/api/watchlist/{email}` 🔒 | List or add watchlist tickers |
| DELETE | `/api/watchlist/{email}/{ticker}` 🔒 | Remove from the watchlist |
| POST | `/api/watchlist/{email}/analyze/{ticker}` 🔒 | AI analysis for a watchlist ticker (cached 30 minutes) |

</details>

<details>
<summary><b>Market data and AI</b></summary>

| Method | Path | Description |
|---|---|---|
| GET | `/api/market-status` | NIFTY 50, SENSEX and BANK NIFTY with sparklines |
| GET | `/api/market-overview` | Top 5 gainers and losers in the Nifty 50 (cached 120 s) |
| GET | `/api/pressure/{ticker}` | Buy and sell pressure from candle volume, VWAP and range position |
| POST | `/api/rag/ingest/{ticker}` 🔒 | Scrape, chunk, embed and index news for a ticker |
| GET | `/api/rag/status/{ticker}` 🔒 | Whether today's collection has chunks |
| POST | `/api/rag/chat/{ticker}` 🔒 | News-grounded answer with sources |
| POST | `/api/agent/chat/{ticker}` 🔒 | Intent-classified chat that can trade (`email` in the body must match the token) |
| POST | `/api/rlhf` 🔒 | Prediction feedback (`TOO_HIGH`, `FAIR` or `TOO_LOW`); the weight is computed server-side |
| GET | `/api/model/status` | Checkpoint location and whether the agent loaded |

</details>

<details>
<summary><b>AI engine (internal, Flask on port 5000)</b></summary>

| Method | Path | Description |
|---|---|---|
| POST | `/api/analyze` | FinBERT headline scoring, summary, fundamentals, CPI and LSTM ranges for one ticker |
| GET | `/api/market-status` | Index snapshot used by the backend |
| POST | `/api/insider-predict` | Runs the trained model on live features with user-supplied news injected |
| POST | `/api/rlhf-internal` | Records weighted, directional feedback; starts fine-tuning at 16 samples |

</details>

## Project structure

```text
finvy-public/
├── backend/
│   ├── main.py                    # FastAPI app: models, auth, portfolio, orders, order bot, RAG and agent routes
│   ├── ai_engine.py               # Flask AI engine: FinBERT, news, fundamentals, CPI, LSTM inference, RLHF hook
│   ├── rag/
│   │   ├── article_scraper.py     # NewsAPI, Yahoo Finance and analyst-view scraping
│   │   ├── chunker.py             # Title, lede and body chunks plus technical and macro text chunks
│   │   ├── embedder.py            # Gemini embeddings (768-d)
│   │   ├── qdrant_store.py        # One Qdrant collection per ticker per day
│   │   ├── retriever.py           # Hybrid dense + BM25 retrieval
│   │   ├── chat_engine.py         # Gemini answer generation with citations
│   │   └── agent.py               # Intent classification and trade execution
│   ├── FINVY MODEL 2.0 - Copy/    # ML package (folder name kept for import compatibility)
│   │   ├── model.py               # FinvyModel: LSTM + Transformer + quantile heads, RLHFFineTuner
│   │   ├── Inference.py           # Live feature building and prediction
│   │   ├── train.py               # Walk-forward cross-validated training
│   │   ├── collect_train.py       # Price, indicator, macro and sentiment dataset builder
│   │   ├── scrape_news.py         # Historical news scraper and FinBERT scorer
│   │   ├── run_pipeline.py        # scrape -> collect -> train in one command
│   │   ├── models/                # finvy_final.pt, finvy_best.pt, training_report.json
│   │   └── tests/                 # Model shape, loss and split tests
│   ├── tests/                     # API tests (auth, sessions, settings, trading, RAG, LLM evals)
│   ├── requirements.txt           # Backend (FastAPI) dependencies
│   └── requirementsml.txt         # AI engine (Flask + ML) dependencies
├── src/
│   ├── App.tsx                    # Dashboard, portfolio, watchlist, orders, chat and wizards
│   ├── OnboardingFlow.tsx         # Login, sign-up, OTP, Google OAuth and profile steps
│   ├── Profilemodal.tsx           # Profile, sessions, settings and account deletion
│   ├── Marketoverview.tsx         # Top gainers and losers
│   ├── landingpage.tsx            # Public landing page
│   ├── Usemarketpolling.ts        # IST-aware polling hook (09:15 to 15:30 IST)
│   └── main.tsx                   # React entry point
├── public/                        # PWA icons, manifest, screenshots
├── docs/                          # In-depth documentation
├── Dockerfile.frontend            # Node build, then nginx
├── Dockerfile.backend             # FastAPI image
├── Dockerfile.ai-engine           # Flask + PyTorch image
├── docker-compose.yml             # frontend, backend, ai-engine, qdrant
├── nginx.conf                     # SPA fallback and /api proxy
└── .env.example                   # Every environment variable, with placeholders
```

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Service boundaries, data model, sequence diagrams, design decisions |
| [ML pipeline](docs/ML_PIPELINE.md) | Features, model, training, uncertainty, FinBERT, risk metrics, RLHF |
| [RAG and agent](docs/RAG_AND_AGENT.md) | Ingestion, chunking, hybrid retrieval, generation, agent intents |
| [Authentication](docs/AUTH.md) | Login methods, sessions, OAuth flow, security model |
| [Deployment](docs/DEPLOYMENT.md) | Docker Compose, nginx, production checklist |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | Common errors and fixes |

## Known limitations

Finvy is a learning project. Read these before relying on any output:

- **Direction is a weak signal.** On the held-out test split, direction accuracy is 53.0% for EOD and 55.2% for 1 week. Treat the base case as weak; the useful output is the range. The 80% bands are conformally calibrated and cover 79.3% (EOD) and 79.0% (1 week) of test outcomes. See [docs/ML_PIPELINE.md](docs/ML_PIPELINE.md#calibrated-bands).
- **Breadth and sector-rank inputs fall back to neutral values** (0.5 and 0) if the Nifty 50 download for them fails; the AI engine logs a warning when this happens.
- **The order bot runs inside the API process**, checks every 120 seconds on weekdays, and ignores exchange hours and holidays.
- **SQLite and a single API process** mean this is not built for many concurrent users.
- **Market data comes from unofficial sources** (Yahoo Finance, NSE public pages) and can be delayed, rate-limited or unavailable.

## Roadmap

- [ ] Align the `Inference.py` feature set with the training set and add a test that loads the checkpoint and predicts
- [ ] Fix RLHF fine-tuning and keep normalisation stats when saving the updated checkpoint
- [ ] Session expiry, rate limiting on OTP and login routes, and moving the OAuth token out of the redirect URL
- [ ] Respect NSE trading hours and holidays in the order bot
- [ ] Sector heatmap in the market overview
- [ ] Postgres option and a separate worker for the order bot
- [ ] Pay down ESLint warnings (mostly `any` types) and make them errors again
- [ ] Docker image builds in CI

Ideas and pull requests are welcome. Open an issue to discuss larger changes first.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, coding style and the pull request process. By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately as described in [SECURITY.md](SECURITY.md).

## License

Released under the [MIT License](LICENSE).

## Acknowledgements

- [ProsusAI/finbert](https://huggingface.co/ProsusAI/finbert) for financial sentiment
- [yfinance](https://github.com/ranaroussi/yfinance) for market data
- [LangChain](https://github.com/langchain-ai/langchain), [Qdrant](https://qdrant.tech) and [Google Gemini](https://ai.google.dev) for retrieval and generation
- [FastAPI](https://fastapi.tiangolo.com), [Flask](https://flask.palletsprojects.com), [PyTorch](https://pytorch.org), [React](https://react.dev), [Vite](https://vite.dev) and [Recharts](https://recharts.org)
- [NewsAPI](https://newsapi.org), Moneycontrol and Economic Times as news sources
