# Deployment

Finvy ships with a Docker Compose setup that runs the whole stack on one host.

- [Topology](#topology)
- [Services](#services)
- [Running it](#running-it)
- [nginx configuration explained](#nginx-configuration-explained)
- [Data and backups](#data-and-backups)
- [Production notes](#production-notes)

## Topology

[![Deployment topology diagram](images/architecture/12-deployment-topology.png)](images/architecture/12-deployment-topology.svg)

Only the `frontend` service publishes a port. Services find each other by name on the Compose network.

## Services

| Service | Dockerfile | Image contents | Startup |
|---|---|---|---|
| `frontend` | `Dockerfile.frontend` | Stage 1: `node:20-alpine` runs `npm ci --legacy-peer-deps` and `npm run build` (`tsc -b && vite build`). Stage 2: `nginx:alpine` with `dist/` and `nginx.conf` | Immediate |
| `backend` | `Dockerfile.backend` | `python:3.11-slim`, build-essential, `backend/requirements.txt` (CPU PyTorch index), the whole `backend/` folder except tests and training data | Creates tables, starts the order-bot thread, loads `finvy_best.pt` |
| `ai-engine` | `Dockerfile.ai-engine` | `python:3.11-slim`, `backend/requirementsml.txt`, `ai_engine.py` and the model package | Downloads `ProsusAI/finbert` from Hugging Face (about 440 MB) on first boot |
| `qdrant` | `qdrant/qdrant:latest` | Vector database | Immediate |

Configuration: `backend` and `ai-engine` load `.env` (`env_file`), and Compose then overrides the service-wiring variables (`AI_ENGINE_URL`, `FRONTEND_URL`, `DATABASE_URL`, `QDRANT_CLOUD_URL`, `QDRANT_API_KEY`).

## Running it

```bash
cp .env.example .env              # set GEMINI_API_KEY (and any optional keys)
docker compose up --build -d
docker compose ps
docker compose logs -f backend    # look for "[OrderBot] Background poller started"
```

Then open http://localhost.

Useful commands:

```bash
docker compose restart backend                 # after editing .env
docker compose up --build -d frontend          # rebuild one service
docker compose exec backend python -c "import main"   # sanity import
docker compose down                            # stop, keep volumes
docker compose down -v                         # stop and DELETE the database and vectors
```

**Reaching FastAPI's `/docs` in Docker.** The backend port is internal. Either run the backend locally (`uvicorn main:app --port 8000`), or temporarily add this to the `backend` service and recreate it:

```yaml
    ports:
      - "127.0.0.1:8000:8000"
```

## nginx configuration explained

```nginx
server {
    listen 80;
    root /usr/share/nginx/html;        # the Vite build output
    index index.html;

    location /api/ {
        proxy_pass http://backend:8000; # Compose DNS name of the FastAPI service
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;        # AI analysis can take up to ~60 s
    }

    location / {
        try_files $uri $uri/ /index.html;   # SPA fallback for /home, /profile/...
    }
}
```

- **Same-origin API.** The browser only ever talks to nginx, so there are no CORS issues in Docker, and the frontend can use relative `/api/...` URLs (`axios.defaults.baseURL = ''`).
- **`proxy_pass` without a trailing slash** keeps the `/api/` prefix, which matches the FastAPI routes.
- **`proxy_read_timeout 120s`** covers the backend's 60-second call to the AI engine during analysis.
- **SPA fallback** sends unknown paths to `index.html` so client-side routes survive a refresh.
- **Google OAuth** works through the proxy because `/api/auth/google/callback` is under `/api/`.

## Data and backups

| Data | Location | Backup |
|---|---|---|
| Users, portfolios, orders, sessions | `finvy-db` volume, `/app/data/finvy.db` | `docker compose exec backend python -c "import sqlite3; s=sqlite3.connect('/app/data/finvy.db'); d=sqlite3.connect('/app/data/backup.db'); s.backup(d)"`, then `docker compose cp backend:/app/data/backup.db .` |
| RAG vectors | `qdrant-data` volume | Rebuildable from sources. Snapshots through the Qdrant API if needed |
| RLHF buffer | `ai-engine` container, `data/rlhf_buffer.*` (not on a volume) | Lost when the container is recreated |
| Model weights | Baked into the images | In git |

## Production notes

The Compose file is meant for local and demo use. Before exposing Finvy publicly:

1. **TLS.** Put a TLS-terminating proxy (Caddy, Traefik, a cloud load balancer) in front of port 80, or add a `listen 443 ssl` server block with certificates. Then set `FRONTEND_URL` and `GOOGLE_REDIRECT_URI` to `https://` URLs.
2. **Secrets.** Set a long random `STATE_SECRET`. Keep `.env` out of images (`.dockerignore` already excludes it) and use your platform's secret store if you have one.
3. **One backend replica.** The order bot runs inside the API process, OTP state is in memory, and SQLite is a single file. Running more than one backend replica would duplicate order execution. Scale out only after moving the bot to its own worker and switching `DATABASE_URL` to Postgres.
4. **Rate limiting.** Add `limit_req` in nginx for `/api/login`, `/api/auth/` and `/api/rag/` (see [AUTH.md](AUTH.md#security-notes)).
5. **Resource sizing.** The AI engine needs roughly 2 GB of RAM (FinBERT plus PyTorch). The backend also loads PyTorch. Plan for about 4 GB in total.
6. **Pin images.** Replace `qdrant/qdrant:latest` with a fixed version tag.
7. **Outbound access.** The backend and AI engine need HTTPS egress to Yahoo Finance, Gemini, NewsAPI, Hugging Face (first boot) and the scraped news sites. Some of these block cloud IP ranges (see [TROUBLESHOOTING.md](TROUBLESHOOTING.md)).
8. **Health checks.** `GET /api/model/status` (backend) and `GET /api/market-status` (AI engine) are cheap enough to use as health probes.
