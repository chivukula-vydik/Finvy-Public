# Troubleshooting

Common problems, what causes them in the code, and how to fix them. Log prefixes such as `[OrderBot]` or `[RAG]` are what to grep for in `docker compose logs <service>`.

- [Setup and startup](#setup-and-startup)
- [Login and accounts](#login-and-accounts)
- [Market data and analysis](#market-data-and-analysis)
- [RAG chat and the agent](#rag-chat-and-the-agent)
- [Orders and the wallet](#orders-and-the-wallet)
- [Frontend and development](#frontend-and-development)

## Setup and startup

**`env file .env not found` from `docker compose up`.**
Compose reads `.env` from the repository root. Run `cp .env.example .env`.

**The AI engine takes minutes to start, or logs `AI Model Failed`.**
On first boot it downloads `ProsusAI/finbert` from Hugging Face. Check that the container can reach `huggingface.co`. If the download fails, `StockBrain.ai_ready` is false and `/api/analyze` returns an empty list. Restart once the network is available.

**Insider predictions return `model_available: false`.**
The backend could not get a prediction from the AI engine's `/api/insider-predict` and used the closed-form fallback. Check the ai-engine logs for `[Insider] predict failed` or `[LSTM] Failed to load inference bridge`, and that `backend/ml/models/finvy_final.pt` is present.

**The backend logs `[RAG] Modules not available yet` or `[Agent] ... not available`.**
A LangChain or Qdrant package is missing or incompatible, and RAG routes return **503**. Reinstall with the pinned ranges in `backend/requirements.txt` (`langchain>=0.2.11,<0.3` and friends). The retriever supports both `langchain_classic` (LangChain 1.x) and `langchain.retrievers` (0.2.x).

**`ModuleNotFoundError: No module named 'langchain_core.pydantic_v1'`.**
A newer `langchain-core` mixed with older community packages. Use a fresh virtual environment and `pip install -r backend/requirements.txt`.

**Docker build is slow or runs out of space.**
The two Python images each install PyTorch (the CPU wheel, through `--extra-index-url https://download.pytorch.org/whl/cpu`). Allow about 6 GB of disk for images and give Docker Desktop at least 4 GB of RAM.

## Login and accounts

**I never receive the email OTP.**
Without `SMTP_USER` and `SMTP_PASS`, codes are printed instead of sent:
```bash
docker compose logs backend | grep "\[OTP\]"
```
With Gmail, `SMTPAuthenticationError` means you need an [App Password](https://support.google.com/accounts/answer/185833), not your normal password. The code is still printed to the log as a fallback.

**"Too many incorrect attempts".**
After 5 wrong codes the OTP is deleted. Request a new one.

**"Verify your email with a one-time code first" when setting a password.**
`/api/auth/set-password` needs an OTP verified for that email in the last 10 minutes (or a logged-in session). The marker is in memory and used once, so a backend restart between verifying and setting the password clears it. Verify again.

**Old accounts cannot log in after upgrading.**
They should work: plain-text passwords from older databases are accepted once and rehashed. If it still fails, use "Forgot password" (email OTP) to set a new one.

**Google sign-in returns 503 "Google OAuth credentials missing".**
Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`, then restart the backend.

**Google redirects back with `?oauth_error=invalid_state`.**
The signed `state` was older than 10 minutes, or `STATE_SECRET` changed between login and callback (for example a restart with a different value). Try again.

**Google error `redirect_uri_mismatch`.**
`GOOGLE_REDIRECT_URI` must match the console entry exactly, including scheme and port. Docker: `http://localhost/api/auth/google/callback`. Local dev: `http://localhost:8000/api/auth/google/callback`, and set `FRONTEND_URL=http://localhost:5173`.

**API calls return 401 or 403 after login.**
401 means the token is missing, unknown or revoked (for example "sign out other devices" from another session). 403 means the token belongs to a different email than the one in the URL or body. Log out and back in.

## Market data and analysis

**Prices show 0, or the gainers and losers lists are empty.**
yfinance calls failed or were rate-limited. Yahoo often throttles cloud and datacenter IPs. The app keeps working and retries on the next poll (90 s during market hours). Wait, or run from a residential network.

**"Cooldown active. Try again in Xm Ys."**
Analysis per holding is limited to once every 30 minutes (`last_analyzed_at`). Watchlist analysis results are cached for 30 minutes.

**The prediction card shows a ±2.2% band that just follows sentiment.**
This is the fallback path, used when the AI engine logs `[LSTM] predict failed` or `[LSTM] Failed to load inference bridge`. The usual cause is yfinance returning no OHLCV for the ticker (see the rate-limit note above). A `Tabular feature mismatch` error means the checkpoint was trained with a different feature list than `collect_train.py` now defines: retrain, or restore the matching `collect_train.py`.

**The news summary is a template ("X has N news items today showing ... sentiment").**
`generate_news_summary` calls Vertex AI with a placeholder project and falls back to this template. Expected with the current code.

**`[sentiment] data/news/sentiment_daily.csv not found` warnings.**
Live inference looks for `data/news/sentiment_daily.csv` (produced by `scrape_news.py`) relative to the working directory, and uses zero sentiment features without it. Harmless for running the app.

**CPI shows a fixed value.**
The RBI and MoSPI endpoints were unreachable, so the hard-coded fallback was used.

## RAG chat and the agent

**`/api/rag/status` returns `reason: qdrant_cloud_unreachable`.**
The backend cannot reach `QDRANT_CLOUD_URL`. In Docker this should be `http://qdrant:6333` (set by Compose). Check `docker compose ps qdrant`. Locally, start `docker run -p 6333:6333 qdrant/qdrant`, or set Qdrant Cloud URL and key.

**`reason: no_context_yet`.**
Nothing has been ingested for this ticker today (collections are per day, in UTC). Run an analysis on the holding, or call `POST /api/rag/ingest/{ticker}` and wait for `[Qdrant] Upserted N documents` in the logs.

**Chat answers "Gemini is currently unavailable".**
The Gemini call failed. Check `GEMINI_API_KEY`, your quota (HTTP 429) and the model names (`gemini-2.0-flash` for chat, `gemini-2.5-flash` for the agent). The backend log shows `[!!!] GEMINI ERROR: ...`.

**`KeyError: 'GEMINI_API_KEY'` or `'QDRANT_CLOUD_URL'` during ingestion.**
These are read with `os.environ[...]` in `embedder.py` and `qdrant_store.py`. Set them in `.env`.

**NewsAPI returns nothing.**
The free tier lags about 24 hours and only covers recent articles. Ingestion asks for the last 2 days for this reason. Without `NEWS_API_KEY`, only Yahoo Finance and analyst pages are used (logged as `NEWS_API_KEY not set, skipping NewsAPI`).

**Hybrid retrieval stopped working after a restart.**
The BM25 index is in memory. The log shows `bm25_cached=no`. Re-ingest the ticker.

**The agent replies "I didn't understand that trade request".**
The intent JSON did not map to a known action. Be explicit: "buy 5 shares", "set stop loss at 2200", "show my orders".

**The agent says "User ... not found" or the endpoint returns 503.**
503 means the agent module failed to import (see above). "User not found" means the `email` in the request does not exist.

## Orders and the wallet

**My stop-loss or limit order did not fill.**
- The bot checks every **120 seconds**, on weekdays only (IST), using the last traded price from Yahoo Finance.
- `stop_loss` and `target_sell` need you to still hold at least the order quantity. Otherwise the order is cancelled with the note "insufficient holdings".
- Look for `[OrderBot] EXECUTED` or `Error processing order` in the backend logs.

**Auto-trading factors are set but nothing trades.**
`trading_configs.is_configured` must be true (finish the setup wizard), and the log shows the reason for each skip, for example `[OrderBot] Skipping buy TCS.NS ...: ai_confidence 12.3 < 40` or `insufficient wallet`. A zero quantity (`qty=0`) means no capital mode or fixed quantity was set.

**The wallet balance did not change after a manual buy, or a sale credited less than expected.**
Manual `add` and `buy-more` record holdings (including backdated real ones) without debiting the wallet. Each holding tracks `wallet_qty`, the shares the wallet actually paid for (agent, order bot and limit-buy fills). Any sale, manual or automatic, credits the wallet only for those shares, so selling hand-entered shares never creates virtual cash. Holdings that existed before this column was added are treated as wallet-funded.

## Frontend and development

**`npm ci` fails with peer dependency errors.**
Use `npm ci --legacy-peer-deps` (as the Dockerfile and CI do). `vite-plugin-pwa` 0.19 declares an older Vite peer range.

**Vite hot reload does not connect locally (`WebSocket connection to 'wss://localhost:443' failed`).**
`vite.config.ts` sets `server.hmr = { clientPort: 443, protocol: 'wss' }` for cloud IDEs. For plain local development, remove the `hmr` block or change it to `{ clientPort: 5173, protocol: 'ws' }`. The app still works without HMR; you just have to refresh manually.

**API calls from `npm run dev` give 502 or `ECONNREFUSED`.**
The Vite proxy forwards `/api` to `http://localhost:8000`. Start the backend first.

**CORS errors when the frontend runs on another origin.**
The backend allows `http://localhost:5173`, `http://127.0.0.1:5173` and `FRONTEND_URL`. Set `FRONTEND_URL` to your frontend's origin.

**Stale UI after a deploy.**
The PWA service worker caches assets (`registerType: 'autoUpdate'`). Hard-refresh, or close every tab of the app once.

**ESLint shows many warnings.**
These are existing debt (mostly `no-explicit-any`) that is deliberately downgraded to warnings. New code should not add more.
