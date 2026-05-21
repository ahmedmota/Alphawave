# Phase 1 Build Plan — AI Quant Research Terminal
## Weeks 1–6: Core Research Loop + Gap Detection

**Generated**: 2026-05-20
**Decision gate**: End of Week 1 (screen-share results). If 3/5 say "I would have used this before my last thesis" → proceed with Weeks 2–6. If kill signal (4/5 say "wouldn't trust AI with money decisions") → halt.
**Companion docs**: BRD_v3, PRD_v3, `~/.gstack/projects/ai-quant-terminal/ahmed-main-design-20260520-182410.md`
**Phase 1 exit criteria** (BRD §5.1): 5 beta users × 5 research reports each without guidance + P95 latency < 90s.

---

## Three design changes from office-hours (burn into foundation)

1. **GapAnalysisOutput as primary Synthesis output** — replaces PRD §4.5 ResearchReport. `directional_view` is kept as `Optional[DirectionalView]` inside GapAnalysisOutput — do not delete it.
2. **Fundamental Agent as Week 3 priority** — Technical, News, Sentiment, Pattern agents deferred to Weeks 4–5. All 5 agents must be running by Week 6. Scope unchanged, sequencing changed.
3. **Eval criterion is recall ≥ 0.7** — not directional accuracy. Measure: gaps caught / ground-truth gaps per ticker across 10-ticker set.

---

## GapAnalysisOutput Schema (canonical — use this everywhere)

```python
class ResearchGap(BaseModel):
    category: str      # "Management share sales", "Debt covenant", etc.
    severity: str      # "HIGH" | "MEDIUM" | "LOW"
    excerpt: str       # verbatim quote from source filing
    source_ref: str    # "10-K 2024, p.47, Risk Factors"
    what_to_check: str # "Verify cadence of insider sales on Form 4"

class RedFlag(BaseModel):
    flag: str          # one-sentence description
    source_ref: str    # filing citation
    severity: str      # "HIGH" | "MEDIUM"

class DirectionalView(BaseModel):  # secondary — omit if trust signals say so
    direction: str     # "BULLISH" | "BEARISH" | "NEUTRAL"
    conviction: float  # 0.0-1.0

class GapAnalysisOutput(BaseModel):
    gaps_detected: list[ResearchGap]           # hero output
    coverage_score: float                      # fraction of 5 standard risk categories found:
                                               # management transactions, debt covenants,
                                               # going-concern language, segment concentration,
                                               # litigation disclosures
    red_flags: list[RedFlag]                   # specific sourced risks
    what_to_investigate_next: list[str]        # concrete next steps for manual deep-dive
    directional_view: Optional[DirectionalView] # secondary, not primary
```

---

## Non-Feature Milestones

| When | Activity | Owner |
|------|----------|-------|
| W1 Day 1 | **Form 4 feasibility check** — validate edgartools supports Form 4 retrieval before prototype depends on it. Fallback: SEC EDGAR full-text search API (`efts.sec.gov`). Result recorded in decisions.md. | Human |
| W1 Days 3–5 | **Screen-shares** — recruit 3–5 people from r/algotrading or finance Twitter. Watch them research a ticker their normal way. Show prototype at end. Ask: "Would you have used this before your last thesis?" Do not pitch. | Human |
| End W1 | **Decision gate** — validate/pivot/kill based on screen-share results. If validate: proceed to W2 infrastructure. If pivot: reassess product shape before writing more code. | Human |
| W2 | **Ground-truth eval set** — for each of 10 tickers, identify one documented adverse event discernible from public filings at the time. See §Eval Set section. | Human + code |

---

## Feature Breakdown

Format: Feature ID | What it does | Acceptance check | Hours | Dependencies

---

### WEEK 1 — Prototype (Days 1–2) + Screen-Shares (Days 3–5)

Goal: Show real users something working before writing a single LangGraph node.

---

**W1.1 — Python environment + minimal FastAPI scaffold**

Sets up the Python 3.11+ virtual environment with all backend dependencies installed, and a bare FastAPI app with a health endpoint.

Acceptance: `uvicorn main:app` starts without errors; `curl http://localhost:8000/api/v1/health` → returns `{"status": "healthy"}`

Hours: 3h

Dependencies: none

---

**W1.2 — 48-hour prototype: gap detection endpoint**

Single FastAPI POST endpoint that takes a ticker, downloads the latest 10-K directly from EDGAR via edgartools (no chunking), passes full text to Claude Sonnet 4.6, returns GapAnalysisOutput JSON. Uses Form 4 if edgartools supports it (per W1 Day 1 feasibility check result); otherwise skips Form 4.

Acceptance: `curl -X POST "http://localhost:8000/api/gap?ticker=AAPL"` → returns HTTP 200 JSON containing `gaps_detected` with ≥ 2 entries, each having non-empty `category`, `severity`, `excerpt` (verbatim from filing), `source_ref` (specific section reference), and `what_to_check`; `coverage_score` is between 0.0 and 1.0; full response is valid JSON (not 500 error).

Hours: 6h

Dependencies: W1.1

Note: Full 10-K text passed directly to Claude — no RAG, no ChromaDB. Estimated cost ~$3–8/ticker. Acceptable for 5 screen-shares; RAG replaces this in Week 3.

---

**W1.3 — Prototype Next.js frontend (single page)**

Minimal Next.js page with a ticker input form that calls the gap detection endpoint and renders GapAnalysisOutput in a readable, print-to-PDF-friendly layout. No auth, no history, no state management beyond the form.

Acceptance: `npm run dev` starts without errors; visiting `http://localhost:3000` shows a ticker input; entering "AAPL" and submitting renders a gap report with the `gaps_detected` list visible; each gap shows its `source_ref`; the page does not overflow when printed to PDF (no horizontal scroll, legible font size).

Hours: 4h

Dependencies: W1.2

---

### WEEK 2 — Foundation Infrastructure + Eval Framework

Goal: Build the production-grade foundation in parallel with Week 1 screen-share debrief. All infrastructure decisions locked before agent development begins.

---

**W2.1 — Full project structure + Docker Compose**

Sets up the monorepo layout (`src/agents/`, `src/api/`, `src/db/`, `src/llm/`, `src/data/`, `tests/`), `.env.example`, `docker-compose.yml` with named volumes for both ChromaDB and DuckDB data directories, `.gitignore` with secrets and data directories excluded, and verifies the full stack starts from a fresh clone.

Acceptance: `docker-compose up --build` starts without errors; `curl http://localhost:8000/api/v1/health` → returns `{"status": "healthy", "version": "1.0.0"}`; `git status` shows no `.env` file in tracked files (must be in `.gitignore`); `docker-compose.yml` contains explicit named volume mounts for `./data/chromadb` and `./data/quant_terminal.db` so that `docker-compose down && docker-compose up` does NOT lose ChromaDB collections or DuckDB rows.

Engineering note: ChromaDB defaults to ephemeral storage — without a volume mount, all embeddings are lost on every container restart, requiring full re-ingestion. Volume paths must be documented in `.env.example`.

Hours: 3h

Dependencies: W1.1

---

**W2.2 — DuckDB schema + idempotent init + write serialization**

Creates the full DuckDB schema (all 8 tables: research_reports, backtest_results, signals, watchlist, pattern_analyses, post_mortems, notification_preferences, notification_log) with indexes, wrapped in an `init_db()` function that is safe to re-run. Implements a module-level `asyncio.Lock` for all DuckDB write operations to prevent concurrent-write race conditions (DuckDB allows only one writer at a time; without serialization, simultaneous research requests fail with a lock timeout).

Acceptance: `python -c "from src.db.schema import init_db; init_db(); print('ok')"` → prints 'ok' without error; `python -c "import duckdb; db=duckdb.connect('./data/quant_terminal.db'); print([r[0] for r in db.execute('SHOW TABLES').fetchall()])"` → prints a list containing all 8 table names; `python tests/test_concurrent_writes.py` → two concurrent calls to the DuckDB write function complete without error and both rows are present in the table (no lock exception).

Engineering note: All DuckDB writes in the codebase must go through `src/db/writer.py` which acquires the write lock. Direct `duckdb.connect().execute()` calls that write are forbidden outside that module.

Hours: 3h

Dependencies: W2.1

---

**W2.3 — Alpaca OHLCV data ingestion (with yfinance fallback)**

Implements the data ingestion pipeline: fetch 2 years of daily OHLCV from Alpaca, persist to DuckDB `ohlcv` table, fall back to yfinance if Alpaca rate-limits or is unavailable.

Acceptance: `curl -X POST "http://localhost:8000/api/v1/internal/ingest?ticker=AAPL"` → returns 200; then `python -c "import duckdb; db=duckdb.connect('./data/quant_terminal.db'); print(db.execute(\"SELECT COUNT(*) FROM ohlcv WHERE ticker='AAPL'\").fetchone()[0])"` → prints a count ≥ 400 (roughly 2 years of trading days); re-running the ingest does not duplicate rows.

Hours: 4h

Dependencies: W2.2

---

**W2.4 — LLM provider abstraction layer**

Implements `LLMProvider` abstract base, `AnthropicProvider`, `OpenAIProvider`, `LLMRouter` with fallback chain, and `LLMResponse` with cost telemetry on every call. Structured output (Pydantic schema → JSON) supported for both providers. Startup validation that fails fast if required API keys are absent.

Acceptance: `python -c "from src.llm.router import build_router; import asyncio; r = build_router(); result = asyncio.run(r.complete(prompt='Reply with only the word: hello')); print(result.provider, result.content.strip())"` → prints `anthropic hello`; with `ANTHROPIC_API_KEY=invalid_key` in `.env`, same command → prints `openai hello`; `result.total_cost_usd` is a positive float in both cases; `ANTHROPIC_API_KEY='' OPENAI_API_KEY='' uvicorn src.api.main:app` → app refuses to start with a clear error listing missing keys (not a runtime error 45s into a request); `python tests/test_llm_fallback_schema.py` → with mocked Anthropic 503, OpenAI fallback returns valid Pydantic-compliant JSON for all 5 agent schemas (FundamentalAnalysis, TechnicalAnalysis, NewsAnalysis, SentimentAnalysis, PatternAnalysis).

Engineering note: Anthropic uses `tool_use` for structured output; OpenAI uses `response_format: {type: "json_object"}`. These behave differently on enum fields and additionalProperties — the fallback path must be tested explicitly, not assumed compatible.

Hours: 6h

Dependencies: W2.1

---

**W2.5 — Eval harness (eval.py) + ground-truth set scaffold + recall scoring spec**

Builds the `eval.py` evaluation harness that runs an agent on all 10 test tickers, saves output to `eval/<agent_name>/<git_sha>/<ticker>.json`, prints latency stats, and provides a recall scoring function for the ground-truth set. Also implements a `--hit-rate` mode for the Pattern Agent that counts how many of the 10 tickers receive a named detected pattern (not None) and reports the hit rate for the ≥30% BRD §5.1 exit criterion.

**Recall scoring rule (exact spec — must not be ambiguous at exit gate):** A gap is scored "caught" if the agent's `source_ref` field in `ResearchGap` references the same 10-K filing year AND the same SEC Item number as the ground-truth entry. Example: ground truth = "10-K FY2023 Item 1A"; agent cites "10-K 2023, p.47, Risk Factors" → MATCH (same year, same Item 1A). Agent cites "10-K 2023 MD&A" for a gap that's in Item 1A → NO MATCH. Agent cites "10-K 2022 Item 1A" for a FY2023 gap → NO MATCH. The MD&A entries (TSLA, DIS) require "MD&A" in the source_ref — citing Item 7 is also acceptable (Item 7 = MD&A).

The ground-truth set documents one known adverse event per ticker (below). Each entry: ticker, adverse event description, which filing disclosed it, specific section, and whether the event was discernible before it became widely known.

| Ticker | Adverse Event | Filing | Section |
|--------|--------------|--------|---------|
| AAPL | India revenue concentration risk (significant % of iPhone sales in single-country market) | 10-K FY2023 | Item 1A Risk Factors |
| NVDA | China export restriction exposure (data center GPU sales risk) | 10-K FY2023 | Item 1A Risk Factors |
| MSFT | Activision acquisition regulatory risk (extended FTC review timeline) | 10-K FY2023 | Item 1A Risk Factors |
| TSLA | Gross margin compression warning from price cuts announced in filings | 10-K FY2022 | MD&A |
| JPM | Commercial real estate loan concentration risk (office sector exposure) | 10-K FY2022 | Item 7A Market Risk |
| XOM | Stranded asset / write-down risk from accelerated energy transition | 10-K FY2021 | Item 1A Risk Factors |
| KO | Foreign currency headwind (significant non-USD revenue exposure) | 10-K FY2023 | Item 1A Risk Factors |
| UNH | Regulatory risk from CMS Medicare Advantage payment rate changes | 10-K FY2023 | Item 1A Risk Factors |
| BA | Supply chain quality escapes (737 MAX supplier audit findings) | 10-K FY2023 | Item 1A Risk Factors |
| DIS | Streaming unit profitability timeline pressure (cash burn disclosures) | 10-K FY2023 | MD&A |

A gap is scored "caught" if the agent's output cites the specific filing section that disclosed it. Recall = caught / total (target ≥ 0.7 by Phase 1 exit).

Acceptance: `python eval.py --dry-run` → prints the 10 tickers and their documented gaps without making any API calls; `python eval.py fundamental_agent --help` → shows usage; `ls eval/` shows the directory exists after any eval run.

Hours: 5h

Dependencies: W2.1

---

### WEEK 3 — Fundamental Agent (RAG Pipeline, Priority Agent)

Goal: The Fundamental Agent is the MVP's core differentiator (SEC RAG + gap detection). Build it before any other agent.

---

**W3.1 — ChromaDB setup + SEC EDGAR filing download**

Sets up ChromaDB local instance with per-ticker collection naming convention, and implements edgartools-based pipeline to download 10-K/10-Q filings as markdown text. Verifies edgartools can retrieve both annual and quarterly filings.

Acceptance: `python -c "from src.db.vector import get_or_create_collection; col = get_or_create_collection('aapl_sec'); print(col.count())"` → prints `0` (empty, no state leak between runs); `python -c "from src.data.edgar import download_filing; text = download_filing('AAPL', form='10-K'); print(len(text) > 5000, 'Risk Factors' in text)"` → prints `True True`.

Hours: 4h

Dependencies: W2.1

---

**W3.2 — Filing chunking + embedding pipeline**

Implements the text chunking (512-token segments, 128-token overlap) and OpenAI `text-embedding-3-small` embedding pipeline; stores chunks with metadata (ticker, form, section, accession_number) in ChromaDB.

Acceptance: After running `python -c "from src.data.edgar_rag import ingest_ticker; ingest_ticker('AAPL')"`, then `python -c "from src.db.vector import query_collection; results = query_collection('aapl_sec', 'revenue growth trend past 3 years', n_results=3); print(len(results), results[0]['text'][:80])"` → prints `3` and a text snippet containing financial content (not an error or empty string).

Hours: 4h

Dependencies: W3.1, W2.4

---

**W3.3 — LangGraph state machine + checkpoint persistence**

Defines the `ResearchState` TypedDict, sets up the LangGraph `StateGraph` with SQLite checkpointer (per-ticker checkpoint DB at `./data/checkpoints/{ticker}.db`), and verifies crash-resume: killing mid-run preserves state and resume re-runs only incomplete nodes. Documents the parallelism pattern before any agent code is written.

**Parallelism design decision (must be written to decisions.md before W3.4):** LangGraph 0.2+ supports parallel node execution via `add_edge(source, [list_of_nodes])` syntax. However, async correctness requires all agent functions to be `async def` and the graph runner to be invoked with `await graph.ainvoke(...)`. Option A is to use LangGraph's native parallel-fan-out; Option B is `asyncio.gather()` wrapping sequential nodes. Document which option is chosen and why. Native fan-out is preferred (simpler state management); `asyncio.gather` is acceptable if fan-out has compatibility issues with the SQLite checkpointer. Either way, run a cold-start timing test on all 5 agents before W4 begins.

Acceptance: `python -c "from src.agents.graph import build_research_graph; g = build_research_graph('TEST'); print('compiled:', g is not None)"` → prints `compiled: True` without error; `python tests/test_checkpoint_resume.py` → test passes (simulates mid-run kill and verifies resume skips already-completed nodes); `decisions.md` contains a "W3.3 parallelism decision" entry before W3.4 coding starts.

Hours: 4h

Dependencies: W2.1, W2.4

---

**W3.4 — Fundamental Analyst Agent**

Implements the full Fundamental Analyst using RAG-retrieved SEC filing excerpts, with gap-detection-first prompt design that produces both `FundamentalAnalysis` schema output AND populates the gaps/red_flags fields of `GapAnalysisOutput`. Cites specific filing sections in `source_ref`.

Acceptance: `python -c "from src.agents.fundamental import run_fundamental_agent; import asyncio; r = asyncio.run(run_fundamental_agent('AAPL')); print(r.confidence, len(r.red_flags) >= 1, len(r.source_filings) >= 1)"` → prints a number 1–10 followed by `True True`; each `source_filing` entry is a real SEC accession number or section reference; total runtime < 45 seconds.

Hours: 7h

Dependencies: W3.2, W3.3, W2.4

---

**W3.5 — Fundamental Agent recall eval + prompt iteration contingency**

Runs the eval harness on the Fundamental Agent across all 10 ground-truth tickers, measures recall against documented gaps, and records result in decisions.md.

Acceptance: `python eval.py fundamental_agent` completes without crashing and prints a recall score between 0.0 and 1.0; score ≥ 0.5 is acceptable at this stage (0.7 is the Phase 1 exit target — prompt iteration continues through Weeks 4–6); result appended to decisions.md.

Hours: 3h (+ contingency: if recall < 0.5, allocate 4–6h of prompt iteration before starting W4; treat as W3.5B in decisions.md. This contingency activates only on recall < 0.5 — do not pre-allocate it.)

Dependencies: W3.4, W2.5

---

### WEEK 4 — Technical, News, Sentiment Agents + 4-Agent Parallel Execution

Goal: Complete 4 of 5 analysts. Pattern Agent (vision) is deferred to Week 5 because it requires the chart rendering pipeline as a prerequisite and has the highest per-call cost.

---

**W4.1 — Technical Analyst Agent**

Implements the TA-Lib indicator computation pipeline (RSI-14, MACD, Bollinger Bands, 50/200-day SMA, ATR-14, support/resistance via local minima/maxima) and the Claude Haiku 4.5 synthesis step producing `TechnicalAnalysis` schema.

Acceptance: `python -c "from src.agents.technical import run_technical_agent; import asyncio; r = asyncio.run(run_technical_agent('AAPL')); print(r.trend, round(r.rsi_14, 1), r.support_level > 0, r.resistance_level > 0)"` → prints a valid trend literal ('bullish'/'bearish'/'sideways'), RSI between 0.0 and 100.0, `True True` for price levels.

Hours: 5h

Dependencies: W2.3, W2.4

---

**W4.2 — News Analyst Agent**

Implements NewsAPI headline fetch + VADER sentiment scoring + key topic extraction + Claude Haiku 4.5 synthesis producing `NewsAnalysis` schema.

Acceptance: `python -c "from src.agents.news import run_news_agent; import asyncio; r = asyncio.run(run_news_agent('AAPL')); print(r.headline_count_7d >= 0, r.dominant_sentiment in ['positive','negative','mixed'], len(r.key_topics) >= 1)"` → prints `True True True`; if NewsAPI returns zero results for a ticker, the agent returns `headline_count_7d=0` and `dominant_sentiment='mixed'` (not an error).

Hours: 4h

Dependencies: W2.4

---

**W4.3 — Sentiment Analyst Agent**

Implements PRAW Reddit fetch (r/wallstreetbets, r/stocks, r/investing) + VADER aggregation + Claude Haiku 4.5 synthesis producing `SentimentAnalysis` schema. VADER scores numerically; LLM sees only aggregated stats (never raw Reddit posts — prompt injection mitigation).

Acceptance: `python -c "from src.agents.sentiment import run_sentiment_agent; import asyncio; r = asyncio.run(run_sentiment_agent('AAPL')); print(r.reddit_mentions_7d >= 0, -1 <= r.reddit_sentiment <= 1, r.social_momentum in ['accelerating','decelerating','stable'])"` → prints `True True True`; completes in under 30 seconds; with `REDDIT_CLIENT_ID` unset, returns placeholder output with `confidence=2` (not an error).

Hours: 4h

Dependencies: W2.4

---

**W4.4 — LangGraph 4-agent parallel execution**

Integrates Fundamental, Technical, News, and Sentiment agents into the LangGraph state machine with `load_reflection → [4 agents in parallel] → synthesis` topology. All nodes checkpointed.

Acceptance: `python -c "from src.agents.graph import run_research_pipeline; import asyncio, time; start=time.time(); r = asyncio.run(run_research_pipeline('AAPL', agents=['fundamental','technical','news','sentiment'])); elapsed=round(time.time()-start,1); done=all(r.get(k) is not None for k in ['fundamental','technical','news','sentiment']); print(f'{elapsed}s, all_done:{done}')"` → prints elapsed time < 70s and `all_done:True`.

Hours: 5h

Dependencies: W3.4, W4.1, W4.2, W4.3, W3.3

---

### WEEK 5 — Pattern Agent + Synthesis + GapAnalysisOutput + Research UI

Goal: Complete the 5th analyst, wire everything into the Synthesis Agent producing GapAnalysisOutput, and deliver the first working end-to-end research flow in the UI.

---

**W5.1 — Chart rendering pipeline (Plotly server-side)**

Implements Plotly server-side candlestick chart rendering: OHLC candles, volume bars, 50/200-day SMA overlays, auto-detected local highs/lows annotated, upper/lower trend channel lines (linear regression on swing highs/lows). Exports to PNG at 1200×800. Caches per-ticker with 24-hour TTL; re-renders only if price has moved >2% since last cache.

Acceptance: `python -c "from src.data.chart import render_chart; import os; path = render_chart('AAPL', lookback_days=90); print(os.path.exists(path), os.path.getsize(path) > 10000, path.endswith('.png'))"` → prints `True True True`; running the command again immediately (no 2%+ price move) returns the same cached path without making a new API call.

Hours: 4h

Dependencies: W2.3

---

**W5.2 — Pattern Agent (vision-based)**

Implements the Pattern Agent: submits the rendered chart PNG to Claude Sonnet 4.6 with vision capability, returns `PatternAnalysis` schema. Uses conservative prompt: "Confidence below 0.5 should result in no clear pattern detected." Saves chart to `./data/charts/{ticker}_{timestamp}.png` for audit.

Acceptance: `python -c "from src.agents.pattern import run_pattern_agent; import asyncio; r = asyncio.run(run_pattern_agent('AAPL')); print(r.pattern_implication in ['bullish','bearish','neutral','unclear'], 0 <= r.pattern_confidence <= 1, len(r.chart_image_url) > 0)"` → prints `True True True`; completes in under 25 seconds; `detected_pattern` may be `None` (that is a valid output, not a failure).

Hours: 5h

Dependencies: W5.1, W2.4

---

**W5.3 — Full 5-agent LangGraph orchestration**

Adds Pattern Agent to the LangGraph state machine, completing the 5-analyst parallel execution. Verifies all 5 agents complete within latency budget.

Acceptance: `python -c "from src.agents.graph import run_research_pipeline; import asyncio, time; start=time.time(); r = asyncio.run(run_research_pipeline('AAPL')); elapsed=round(time.time()-start,1); done=all(r.get(k) is not None for k in ['fundamental','technical','news','sentiment','pattern']); print(f'{elapsed}s, all:{done}')"` → prints elapsed time < 75s and `all:True`.

Hours: 3h

Dependencies: W5.2, W4.4

---

**W5.4 — Synthesis Agent (GapAnalysisOutput primary output)**

Implements the Synthesis Agent that combines all 5 analyst outputs into `GapAnalysisOutput`. `gaps_detected` is the hero output — synthesizes and deduplicates gaps found across all analysts, sourced to specific filing sections. `coverage_score` = fraction of 5 standard risk categories (management transactions, debt covenants, going-concern language, segment concentration, litigation disclosures) with evidence found. `directional_view` is Optional and secondary. Persists result to DuckDB `research_reports` table.

Acceptance: `python -c "from src.agents.synthesis import run_synthesis; import asyncio; r = asyncio.run(run_synthesis('AAPL')); print(len(r.gaps_detected) >= 2, 0 <= r.coverage_score <= 1, r.gaps_detected[0].source_ref != '')"` → prints `True True True`; DuckDB row count for `research_reports` increments by 1 after each call.

Hours: 6h

Dependencies: W5.3, W2.2

---

**W5.5 — Reflection Agent (read-only) [SHOULD-HAVE — deferrable to W6 if time pressure]**

Implements the Reflection Agent that queries DuckDB for prior signals on the ticker (up to 3 within 180 days) and builds a `reflection_context` string injected into the Synthesis Agent's prompt. Read-only at this stage — post-mortem job is Phase 3.

W5.6 compiles and ships without this feature (the reflection panel is hidden/empty when no history exists). If time pressure emerges in W5, defer W5.5 to W6 as a polish task — it is not on the critical path for BRD §5.1 exit criteria.

Acceptance: After manually inserting a fake historical signal row for AAPL in DuckDB with a direction and conviction, `python -c "from src.agents.reflection import build_reflection_context; import asyncio; ctx = asyncio.run(build_reflection_context('AAPL')); print(len(ctx) > 0, 'AAPL' in ctx)"` → prints `True True`; for 'ZZZZ' (no history) → returns empty string (not an error).

Hours: 4h

Dependencies: W2.2, W5.4

---

**W5.6 — Research API endpoint + report UI page**

Implements `POST /api/v1/research` endpoint that triggers the full 5-agent + Synthesis pipeline and returns GapAnalysisOutput JSON. Implements the Next.js research report page: ticker input → loading state → rendered gap report with all sections (gaps list with source refs, coverage score gauge, red flags, what to investigate next, reflection panel, optional directional view).

Acceptance: `curl -X POST "http://localhost:8000/api/v1/research" -H "Content-Type: application/json" -d '{"ticker":"AAPL"}' -m 90` → returns HTTP 200 with valid GapAnalysisOutput JSON (not a timeout, not a 500); `gaps_detected` has ≥ 2 entries; visiting `http://localhost:3000` → entering 'AAPL' → clicking Research → report renders with gaps visible showing `source_ref` field; total latency < 90s end-to-end.

Hours: 7h

Dependencies: W5.4, W5.5, W1.3

---

### WEEK 6 — Polish, Latency, Eval Validation, Beta Onboarding

Goal: Achieve Phase 1 exit criteria. Everything works for AAPL end-to-end. 5 beta users onboarded.

---

**W6.1 — Report history page [SHOULD-HAVE — deferrable to Week 7 if time pressure]**

Next.js page at `/history` listing all prior research reports from DuckDB: ticker, date, coverage score, gap count. Each row links to the full report. Supports filter by ticker.

This feature is not required for BRD §5.1 exit criteria (5 users × 5 reports). If W6.2 latency optimization or W6.4 recall eval needs extra time, defer W6.1 to Week 7. Do it only after W6.2, W6.3, and W6.4 are green.

Acceptance: After running at least one research report, visiting `http://localhost:3000/history` → shows a table with at least one row for the researched ticker; clicking a row navigates to the full report; page loads in under 2 seconds.

Hours: 3h

Dependencies: W5.6

---

**W6.2 — Latency profiling + optimization**

Profiles each agent's P95 latency against PRD §4.1 budget. Identifies the slowest path (usually Fundamental Agent) and applies targeted optimizations: chunk cache warm-up, parallelism tuning, token budget reduction if needed.

Acceptance: `python eval.py --timing-only AAPL MSFT NVDA TSLA JPM` runs all 5 research pipelines and prints per-agent P95 latency and end-to-end P95; end-to-end P95 ≤ 90s across these 5 tickers; Fundamental Agent P95 ≤ 45s; results appended to decisions.md.

Hours: 5h

Dependencies: W5.6

---

**W6.3 — Graceful partial results (one agent fails → others complete)**

Adds error handling to the LangGraph pipeline so a single agent failure does not abort the whole report. Failed agents return a sentinel value; Synthesis skips them and notes reduced coverage.

Acceptance: Run research with `NEWSAPI_KEY=invalid_key` set → endpoint returns HTTP 200 (not 500); response JSON has `news_analyst` section marked as unavailable or with `confidence=0`; `gaps_detected` list is populated from the 4 remaining agents; coverage_score reflects the missing agent.

Hours: 4h

Dependencies: W5.6

---

**W6.4 — Full recall eval (Fundamental Agent + Synthesis)**

Runs eval harness on all 10 ground-truth tickers through the full pipeline (Fundamental Agent + Synthesis), measuring recall against the documented adverse events. This is the pre-exit-gate accuracy check.

Acceptance: `python eval.py fundamental_agent` and `python eval.py synthesis_agent` both complete without crashing; Fundamental Agent recall score ≥ 0.7 (Phase 1 exit target); if < 0.7, this is a prompt iteration item documented in decisions.md — it blocks the Phase 1 exit gate, not this task; results appended to decisions.md.

Hours: 4h

Dependencies: W6.2, W2.5

---

**W6.5 — Beta onboarding materials**

Creates `README.md` with quickstart instructions, `.env.example` with all required API keys documented, and a `BETA_ONBOARDING.md` with the first-research walkthrough.

Acceptance: A fresh WSL checkout following README.md step-by-step (filling in real API keys) results in `curl http://localhost:8000/api/v1/health` returning `{"status":"healthy"}` without additional help; README includes the `curl -X POST /api/v1/research` AAPL test command; `.env.example` lists all required keys: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `ALPACA_API_KEY`, `NEWSAPI_KEY`, `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`.

Hours: 3h

Dependencies: W6.3

---

## Summary Table

| Feature ID | Description | Hours | Depends On |
|-----------|-------------|-------|-----------|
| W1.1 | FastAPI scaffold + health endpoint | 3 | — |
| W1.2 | 48-hr prototype: gap detection endpoint | 6 | W1.1 |
| W1.3 | Prototype Next.js single page | 4 | W1.2 |
| W2.1 | Full project structure + Docker | 3 | W1.1 |
| W2.2 | DuckDB schema + idempotent init + write serialization | 3 | W2.1 |
| W2.3 | Alpaca OHLCV ingestion + yfinance fallback | 4 | W2.2 |
| W2.4 | LLM provider abstraction + startup env validation + fallback tests | 6 | W2.1 |
| W2.5 | Eval harness + ground-truth set + recall scoring spec + pattern hit-rate mode | 5 | W2.1 |
| W3.1 | ChromaDB setup + EDGAR filing download | 4 | W2.1 |
| W3.2 | Filing chunking + embedding pipeline | 4 | W3.1, W2.4 |
| W3.3 | LangGraph state machine + checkpoint persistence | 4 | W2.1, W2.4 |
| W3.4 | Fundamental Analyst Agent | 7 | W3.2, W3.3, W2.4 |
| W3.5 | Fundamental Agent recall eval + prompt iteration contingency (+4–6h if recall<0.5) | 3 | W3.4, W2.5 |
| W4.1 | Technical Analyst Agent | 5 | W2.3, W2.4 |
| W4.2 | News Analyst Agent | 4 | W2.4 |
| W4.3 | Sentiment Analyst Agent | 4 | W2.4 |
| W4.4 | LangGraph 4-agent parallel execution | 5 | W3.4, W4.1, W4.2, W4.3, W3.3 |
| W5.1 | Chart rendering pipeline (Plotly server-side) | 4 | W2.3 |
| W5.2 | Pattern Agent (vision-based) | 5 | W5.1, W2.4 |
| W5.3 | Full 5-agent LangGraph orchestration | 3 | W5.2, W4.4 |
| W5.4 | Synthesis Agent (GapAnalysisOutput primary) | 6 | W5.3, W2.2 |
| W5.5 | Reflection Agent read-only [SHOULD-HAVE — deferrable to W6] | 4 | W2.2, W5.4 |
| W5.6 | Research API endpoint + report UI page | 7 | W5.4, W5.5, W1.3 |
| W6.1 | Report history page [SHOULD-HAVE — deferrable to W7] | 3 | W5.6 |
| W6.2 | Latency profiling + optimization | 5 | W5.6 |
| W6.3 | Graceful partial results | 4 | W5.6 |
| W6.4 | Full recall eval (Fundamental + Synthesis) | 4 | W6.2, W2.5 |
| W6.5 | Beta onboarding materials | 3 | W6.3 |

**Total estimated hours**: ~131h across 6 weeks (~22h/week). For a 2-person team working 25h/week each on this project, this is achievable with some slack for debugging and iteration.

---

## Weekly Demo Targets (§4.7 integration backstop)

| End of week | "AAPL works end-to-end" means |
|------------|-------------------------------|
| Week 1 | `curl POST /api/gap?ticker=AAPL` → GapAnalysisOutput with ≥ 2 gaps sourced to real 10-K sections; renders in the prototype page |
| Week 2 | AAPL OHLCV stored in DuckDB (≥400 rows); LLM router switches to OpenAI when Anthropic key invalidated |
| Week 3 | Fundamental Agent produces FundamentalAnalysis with `source_filings` citing real SEC accession numbers; recall eval shows ≥ 0.5 |
| Week 4 | AAPL gets all 4 analyst outputs (Fundamental + Technical + News + Sentiment) in parallel via LangGraph in < 70s |
| Week 5 | Full 5-agent run → Synthesis → GapAnalysisOutput with ≥ 2 gaps rendered in the UI with source refs visible; Reflection panel appears when prior history exists |
| Week 6 | Full AAPL flow in < 90s P95; graceful partial result on news API failure; recall ≥ 0.7; beta user can onboard from README alone |

Screenshot each weekly demo to `docs/demos/week-N.png`.

---

## Phase 1 Exit Gate Checklist

Must be 100% green before calling Phase 1 done (run before any gstack /review):

```
[ ] W1.1–W6.5 acceptance checks all pass (run regression sweep §4.6)
[ ] Weekly demo Week 6 passes (AAPL full flow < 90s)
[ ] Fundamental Agent recall score ≥ 0.7 (from W6.4)
[ ] 5 beta users complete 5+ research reports without guidance (BRD §5.1)
[ ] Pattern Agent surfaces a named pattern on ≥ 30% of charts across 10-ticker eval (BRD §5.1)
[ ] P95 latency < 90s (from W6.2)
[ ] No hardcoded API keys in git history (security check)
[ ] Graceful partial results work (W6.3 acceptance check)
```

---

## What is NOT in Phase 1

Do not build these — they are Phase 2 or later:
- VectorBT backtesting (Phase 2, Week 7)
- Bull/Bear debate agents (Phase 3, Week 11)
- Risk Agent / Kelly position sizing (Phase 3, Week 12)
- Daily email digest (Phase 3, Week 13)
- Webhook push (Phase 3, Week 14)
- Nightly post-mortem cron job (Phase 3, Week 12)
- User authentication / multi-user (post-MVP)
- Watchlist feature (Phase 3, Week 13)
- Signal output schema (Phase 3, Week 12)

The Reflection Agent in Phase 1 is read-only: it reads historical signals but does not generate post-mortems. Post-mortem generation is Week 12.
