# Alphawave

AI-powered quantitative research terminal for equity analysis. Five specialist AI agents — Fundamental, Technical, News, Sentiment, and Pattern — run in parallel via LangGraph and synthesize findings into structured research reports, trading signals, and position sizing recommendations for any S&P 500 ticker.

---

## What it does

- **5-agent parallel analysis** — each agent specialises in one data domain (SEC filings, price/volume, news, Reddit sentiment, chart patterns)
- **Synthesis report** — gaps detected, coverage score, red flags, directional view with conviction score, and Kelly-sized position recommendation
- **Backtesting** — VectorBT momentum strategy with parameter grid search and equity curve visualisation
- **Signal pipeline** — Bull/Bear/Risk debate → final SignalOutput with stop-loss and take-profit levels
- **Daily digest** — email summary of signal changes across your watchlist
- **Webhook push** — POST signal changes to any HTTPS endpoint with HMAC signature

---

## Prerequisites

- **WSL Ubuntu** (all commands assume WSL terminal — not PowerShell or CMD)
- Python 3.11+: `python3 --version`
- Node.js 18+: `node --version`
- Git: `git --version`

---

## Quickstart

### 1. Clone and enter the repo

```bash
git clone https://github.com/ahmedmota/Alphawave.git alphawave
cd alphawave
```

### 2. Copy and fill in environment variables

```bash
cp .env.example .env
```

Open `.env` in your editor and fill in every key. Required keys before the backend will start:

| Key | Where to get it |
|-----|----------------|
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `OPENAI_API_KEY` | platform.openai.com (fallback LLM) |
| `ALPACA_API_KEY` + `ALPACA_SECRET_KEY` | alpaca.markets → API Keys |
| `EDGAR_IDENTITY` | Any name + email, e.g. `Your Name you@example.com` (required by SEC) |
| `NEWSAPI_KEY` | newsapi.org (free tier is fine) |
| `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | reddit.com/prefs/apps → create "script" app |

Optional keys (leave blank to skip):

| Key | Purpose |
|-----|---------|
| `RESEND_API_KEY` | Daily email digest |
| `SENTRY_DSN` | Error tracking |
| `LANGSMITH_API_KEY` | LLM call tracing |

### 3. Create Python virtual environment and install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 4. Start the backend

```bash
source venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

On first launch the server initialises the DuckDB schema automatically:

```
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### 5. Verify the health check

```bash
curl http://localhost:8000/api/v1/health
# → {"status": "healthy", "version": "1.0.0"}
```

### 6. Run your first research report

```bash
curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}' | python3 -m json.tool | head -60
```

This triggers the full 5-agent pipeline. Expect 30–90 seconds on first run (SEC filings are downloaded and embedded into ChromaDB). Subsequent runs are faster because filings are cached.

Response fields:

| Field | Description |
|-------|-------------|
| `gaps_detected` | 3–7 specific information gaps with SEC section citations |
| `coverage_score` | Fraction of 5 risk categories with evidence |
| `red_flags` | Genuinely concerning signals (0–5) |
| `directional_view` | BULLISH / BEARISH / NEUTRAL with conviction score |
| `pattern_detected` | Chart pattern if one was identified |

---

## Frontend

The Next.js UI lives in `frontend/`. Requires the backend running first.

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

> **WSL note:** if the frontend can't reach the backend, set `BACKEND_URL=http://127.0.0.1:8000` in `frontend/.env.local`.

---

## Docker

```bash
cp .env.example .env          # fill in keys first
docker-compose up --build
```

The `./data/` directory is bind-mounted so ChromaDB collections and DuckDB rows survive container restarts.

---

## Running evaluations

```bash
source venv/bin/activate

# Run fundamental agent on all 10 test tickers
python eval.py fundamental_agent

# Time the full 5-agent pipeline
python eval.py --timing-only --tickers AAPL,MSFT,NVDA,TSLA,JPM

# Check pattern agent hit rate
python eval.py pattern_agent --hit-rate
```

Outputs saved to `eval/<agent_name>/<git_sha>/<ticker>.json`.

---

## Project layout

```
src/
├── agents/       LangGraph agents (fundamental, technical, news, sentiment, pattern, synthesis)
├── api/          FastAPI routes
├── data/         EDGAR ingestion, Alpaca OHLCV, ChromaDB RAG
├── db/           DuckDB schema + queries
├── llm/          LLM provider abstraction (Anthropic → OpenAI fallback)
├── models/       Pydantic output schemas
└── jobs/         APScheduler jobs (nightly post-mortem, daily digest)
frontend/         Next.js 14 App Router UI
eval/             Evaluation harness outputs
data/             Runtime data (DuckDB, ChromaDB, checkpoints) — gitignored
docs/             Phase plans, decisions log, retros, demo screenshots
```

---

## Stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js 14 (App Router), Tailwind CSS, shadcn/ui, Zustand |
| Backend | FastAPI (async), Python 3.11+ |
| Agent orchestration | LangGraph 0.2+ with SQLite checkpointer |
| LLM | Claude Sonnet 4.6 + Haiku 4.5 (primary); OpenAI GPT-4o (fallback) |
| Vector DB | ChromaDB (local, embedded) |
| Time-series DB | DuckDB (local file) |
| Backtesting | VectorBT |
| TA indicators | TA-Lib + pandas-ta |
| Email | Resend |
| Scheduler | APScheduler |

---

## Beta onboarding

See [BETA_ONBOARDING.md](BETA_ONBOARDING.md) for a step-by-step guide to your first research session, how to interpret the gap analysis, and how to configure signal notifications.
