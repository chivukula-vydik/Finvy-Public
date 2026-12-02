# RAG chat and the trading agent

Finvy's chat panel is backed by two pieces of code in `backend/rag/`:

- a **retrieval-augmented generation (RAG)** pipeline that answers questions about a stock from freshly scraped news, analyst views, technicals and macro context, with citations, and
- an **agent** that reads each message, decides whether it is a question or a trade instruction, and acts on it.

- [Components](#components)
- [Ingestion](#ingestion)
- [Chunking](#chunking)
- [Embeddings and Qdrant](#embeddings-and-qdrant)
- [Hybrid retrieval](#hybrid-retrieval)
- [Generation with citations](#generation-with-citations)
- [The agent](#the-agent)
- [API](#api)
- [Evaluation](#evaluation)
- [Limitations](#limitations)

## Components

[![Rag components diagram](images/architecture/09-rag-components.png)](images/architecture/09-rag-components.svg)

## Ingestion

Ingestion starts in two ways:

- automatically, as a FastAPI `BackgroundTask` after a portfolio analysis (`POST /api/portfolio/{email}/analyze/{id}`), and
- explicitly, with `POST /api/rag/ingest/{ticker}`.

Both call `_run_ingestion(ticker, risk)` in `api/market.py`:

[![Rag ingestion diagram](images/architecture/rag-ingestion.png)](images/architecture/rag-ingestion.svg)

`article_scraper.ingest_ticker` collects from three sources and deduplicates by URL:

| Source | How | What you get |
|---|---|---|
| **NewsAPI** | `/v2/everything`, query `"<Company>" AND (stock OR shares OR NSE OR earnings OR revenue)`, last 2 days, 15 results | Title, description and content snippet (needs `NEWS_API_KEY`) |
| **Yahoo Finance** | `yf.Ticker(t).news`, first 8 items | Title and link |
| **Analyst views** | Scrapes the Moneycontrol stock-advice page and the Economic Times recommendations table | Text blocks tagged `expert_call`, with a parsed rating (buy, sell, hold, …) and target price where found |

The company name comes from `yfinance` `longName` or `shortName`. Requests rotate desktop user agents and time out after 12 to 15 seconds.

## Chunking

`chunker.chunk_articles` turns each article into several LangChain `Document`s, so short, high-signal text can be retrieved on its own:

| Chunk type | Content | Metadata flag |
|---|---|---|
| Title | `[Source] TICKER - Title` | `is_title = true` |
| Lede | Title plus the first 120 words | `is_lede = true` |
| Body | The rest after word 100, split by `RecursiveCharacterTextSplitter` (1,200 characters, 200 overlap); pieces under 80 characters are dropped | (none) |
| Technical analysis | Plain-English sentences built from beta, RSI, Sharpe and volume pressure (`technicals_to_nl`) | `source_type = technical` |
| Macro context | Live USD/INR and the last QQQ (NASDAQ) session move (`macro_to_nl`) | `source_type = macro` |

Text is cleaned of boilerplate ("Also read", "Subscribe", disclaimers). Every chunk carries `ticker`, `source`, `source_type`, `url`, `title`, `scraped_at` and a **recency weight**:

| Article age | < 8 h | < 24 h | < 48 h | < 96 h | older |
|---|---|---|---|---|---|
| `recency_weight` | 1.0 | 0.9 | 0.7 | 0.5 | 0.3 |

The weight is shown to the LLM (chunks of 0.9 or more are tagged `[today]`). It does not re-rank results.

## Embeddings and Qdrant

- **Embeddings:** `GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001", output_dimensionality=768)`.
- **Store:** `langchain_qdrant.QdrantVectorStore`, cosine distance, 768 dimensions.
- **Collection naming:** `{ticker with dots as underscores, lowercase}_{YYYY_MM_DD}` in UTC, for example `tcs_ns_2026_12_02`. A collection is created on first write each day.
- **Connection:** `QDRANT_CLOUD_URL` with an optional `QDRANT_API_KEY`. Docker Compose points it at the bundled `qdrant` container. Qdrant Cloud works too.

`GET /api/rag/status/{ticker}` reports `ready: true` once today's collection has at least one point. The frontend uses it to decide whether to offer chat or to start ingestion.

The trade-offs of daily collections are covered in [ARCHITECTURE.md](ARCHITECTURE.md#design-decisions-and-trade-offs).

## Hybrid retrieval

`retriever.retrieve(ticker, query, top_k=8)`:

1. Logs a regex-detected **query intent** (`expert_call`, `technical` or `macro`) for debugging. It does not filter results.
2. Builds a **dense retriever** over today's collection (top 8 by cosine similarity).
3. If an in-memory **BM25** retriever is cached for today's collection (built at ingestion, k = 15), combines both with LangChain's `EnsembleRetriever` using weights **0.6 dense / 0.4 BM25** (weighted reciprocal rank fusion).
4. Returns the top 8 documents.

If the API process restarted since ingestion, the BM25 cache is empty and retrieval is dense only until the ticker is ingested again.

## Generation with citations

`chat_engine.chat(ticker, query, history)` builds one prompt:

```text
<system rules>
--- CONTEXT ---
[1] Moneycontrol [today]: ...chunk text...
[2] Technical Analysis [today]: ...
--- END CONTEXT ---
--- CONVERSATION SO FAR ---      (last 8 turns, if any)
User: ...
Finvy AI: ...
--- END CONVERSATION ---
User: <question>
Finvy AI:
```

The system rules tell the model to prefer the context, fall back to general knowledge when needed, **cite sources inline as `[Source Name]`**, give detailed explanations, and never give personal financial advice.

The model is `gemini-2.0-flash` (`temperature 0.1`, `max_output_tokens 2048`) through `langchain_google_genai`. The response is:

```json
{
  "answer": "TCS fell 2% after ... [Moneycontrol] ...",
  "sources": [{"name": "Moneycontrol", "url": "https://..."}],
  "chunks_used": 8,
  "context_available": true
}
```

`sources` is deduplicated by URL, or by name when there is no URL. If Gemini fails, a fallback returns the first substantial sentence of the top chunk.

## The agent

`agent.agent_chat(ticker, email, query, history)` is a **classify, then execute** agent. One Gemini 2.5 Flash call (REST `generateContent`, thinking tokens filtered out) returns strict JSON:

```json
{"action": "stop_loss", "qty": 10, "price": 2200, "reasoning": "User wants to protect the position"}
```

Markdown code fences are stripped before parsing. If the JSON is invalid, the action defaults to `info`.

[![Agent intents diagram](images/architecture/10-agent-intents.png)](images/architecture/10-agent-intents.svg)

### Intent mapping

| Intent | Example message | Action taken | DB writes |
|---|---|---|---|
| `info` | "Why did TCS fall today?" | Runs the RAG chat and returns its answer and sources | (none) |
| `buy` | "Buy 5 shares" | Market buy at the live price. Qty defaults to 1. Rejected if the wallet is short | `stocks`, `trading_configs.virtual_cash`, `conditional_orders` (`market_buy`, `triggered`, `created_via = chat`) |
| `sell` | "Sell 3" | Market sell at the live price. Rejected if holdings are short. Returns P&L | `stocks`, wallet, `conditional_orders` (`market_sell`) |
| `stop_loss` | "Set stop loss at 2200" | Creates an active stop-loss. Price defaults to live, qty to the full holding | `conditional_orders` (`active`) |
| `target_sell` | "Sell all if it hits 4500" | Creates an active target sell | `conditional_orders` |
| `limit_buy` | "Buy 10 if it drops to 3800" | Creates an active limit buy | `conditional_orders` |
| `list_orders` | "Show my orders" | Lists active orders for this ticker (matches `TCS`, `TCS.NS` and the given form) | (none) |
| `set_factors` | "Change my RSI buy level" | Routed to RAG chat today. Factors are edited in the UI form | (none) |

Orders created here are executed later by the order bot ([ARCHITECTURE.md](ARCHITECTURE.md#b-a-conditional-order-triggering)). The wallet is only touched when the user has a `trading_configs` row.

### Safety

- `/api/agent/chat/{ticker}` requires a session token, and the `email` in the body must belong to that session (403 otherwise).
- The frontend only enables agentic features after the user accepts the agent terms (in OnboardingFlow or the profile settings, stored as `finvy_agent_terms`).
- All money is virtual. There is no broker integration.

## API

| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/rag/ingest/{ticker}` 🔒 | (none) | `{status: "ingestion_started"}` |
| GET | `/api/rag/status/{ticker}` 🔒 | (none) | `{ready, chunks, qdrant_cloud, reason, collection}` |
| POST | `/api/rag/chat/{ticker}` 🔒 | `{query, history}` | `{answer, sources, chunks_used, context_available}` |
| POST | `/api/agent/chat/{ticker}` 🔒 | `{query, history, email}` | `{answer, sources, tools_used, order_created}` |

`history` is a list of `{"role": "user" | "assistant", "content": "..."}`.

## Evaluation

- `backend/tests/test_rag.py`: tests for the embedder, chunking metadata, collection naming and Qdrant connectivity. They use real clients, so they need `GEMINI_API_KEY` and a reachable Qdrant at `QDRANT_CLOUD_URL` (default `http://localhost:6333`).
- `backend/tests/test_eval_finvy.py`: LLM-judged evaluation with [DeepEval](https://github.com/confident-ai/deepeval) using Gemini as the judge. Covers faithfulness, answer relevancy, contextual precision, recall and relevancy, hallucination, bias and toxicity. It needs `GEMINI_API_KEY` and network access, so it is not run in CI.

## Limitations

- One action per message. The agent does not chain steps or ask clarifying questions.
- The agent's market buy and sell do not check `authorized_tickers` or `max_concurrent_trades`.
- `set_factors` is recognised but not executed from chat.
- Scraped sources can change their HTML at any time. Analyst-view scraping fails quietly when they do.
- The intent regex in the retriever is informational only.
- Collections are never pruned.
