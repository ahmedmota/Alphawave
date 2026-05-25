# AI Quant Research Terminal

Multi-agent research platform for equity analysis. Five specialist AI agents (Fundamental, Technical, News, Sentiment, Pattern) run in parallel via LangGraph and synthesize findings into a structured gap-analysis report for any S&P 500 ticker.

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
git clone <repo-url> ai-quant-terminal
cd ai-quant-terminal
```

### 2. Copy and fill in environment variables

```bash
cp .env.example .env
```

Open `.env` in your editor and fill in every key. Required keys that must have real values before the backend will work:

| Key | Where to get it |
|-----|----------------|
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `OPENAI_API_KEY` | platform.openai.com (fallback LLM) |
| `ALPACA_API_KEY` + `ALPACA_SECRET_KEY` | alpaca.markets → API Keys |
| `EDGAR_IDENTITY` | Any name + email, e.g. `Your Name you@example.com` (required by SEC) |
| `NEWSAPI_KEY` | newsapi.org (free tier is fine) |
| `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | reddit.com/prefs/apps → create "script" app |

Keys that are optional for MVP (leave blank to skip):

- `RESEND_API_KEY` — email digest (Phase 3 only)
- `SENTRY_DSN`, `LANGSMITH_API_KEY` — observability (optional)

### 3. Create Python virtual environment and install dependencies

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

This installs FastAPI, LangGraph, ChromaDB, DuckDB, pandas-ta, and all agent dependencies.

### 4. Start the backend

```bash
source venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

On first launch the server automatically initialises the DuckDB schema. You should see:

```
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000
```

### 5. Verify the health check

Open a second terminal:

```bash
curl http://localhost:8000/api/v1/health
```

Expected response:

```json
{"status": "healthy", "version": "1.0.0"}
```

### 6. Run your first research report

```bash
curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}' | python3 -m json.tool | head -60
```

This triggers the full 5-agent pipeline on AAPL. Expect 30–90 seconds on first run (SEC filings are downloaded and embedded into ChromaDB). Subsequent runs on the same ticker are faster because filings are cached.

The response includes:

- `gaps_detected` — 3–7 specific information gaps with SEC section citations
- `coverage_score` — fraction of 5 risk categories with evidence
- `red_flags` — genuinely concerning signals (0–5)
- `directional_view` — BULLISH / BEARISH / NEUTRAL with conviction score
- `pattern_detected` — chart pattern if one was identified

---

## Frontend (optional)

The Next.js UI lives in `frontend/`. It requires the backend to be running first.

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000.

> **WSL note:** if the frontend can't reach the backend, edit `frontend/.env.local` and set:
> ```
> BACKEND_URL=http://127.0.0.1:8000
> ```

---

## Docker (alternative to manual setup)

```bash
cp .env.example .env          # fill in keys
docker-compose up --build
```

The data directory (`./data/`) is bind-mounted so ChromaDB collections and DuckDB rows survive restarts.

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
└── jobs/         APScheduler jobs (Phase 3)
frontend/         Next.js 14 App Router UI
eval/             Evaluation harness + ground truth + scoring
data/             Runtime data (DuckDB file, ChromaDB, checkpoints) — gitignored
docs/             Phase plans, decisions log, retros, demo screenshots
```

---

## Onboarding walkthrough

See [BETA_ONBOARDING.md](BETA_ONBOARDING.md) for a step-by-step guide to your first research session, what the output means, and how to interpret the gap analysis.
