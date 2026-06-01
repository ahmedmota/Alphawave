# Phase 3 Plan — Risk Layer + Signal Output + Distribution (Weeks 11-14)

**Created**: 2026-06-01
**PRD reference**: §6 (Phase 3 spec), §13 (W11-14 build plan), BRD §4.3
**Scope**: Bull/Bear debate agents, Risk Agent (Kelly/VaR), Signal Output schema,
Watchlist CRUD, Signal accuracy tracking, Email digest (Resend.com), Webhook push (HMAC).
**Structure**: W11 debate, W12 signal pipeline, W13 watchlist only (lighter validation week), W14 digest + webhook + accuracy.

**New dependencies** (add to requirements.txt before W12.2):
- `pandas-market-calendars>=0.22` — trading day arithmetic in post-mortem job
- `scipy>=1.11` — VaR/CVaR calculations in Risk Agent

**Key design decisions from autoplan review:**
- Schema migrations are idempotent (check column exists before ALTER TABLE ADD COLUMN)
- Debate result stored in `signals.debate_transcript` only — not persisted to `research_reports`
- Trading day arithmetic uses `pandas_market_calendars` (not naive `timedelta`) to handle NYSE holidays
- Webhook SSRF protection: resolve hostname at socket level; block RFC 1918, loopback, link-local, HTTP-only URLs
- Email digest includes `List-Unsubscribe` header + signed unsubscribe link (CAN-SPAM compliance)
- APScheduler started last in FastAPI `lifespan` context, after `init_db()`; shutdown with `wait=False`
- Signal accuracy endpoint returns `{"accuracy": null, "graded_count": 0}` when no graded signals exist yet

**Phase 3 exit criteria** (BRD §5.1):
- Signal infrastructure working: 50+ signals emitted, accuracy measurement clock started
- First post-mortem job run confirmed
- At least 1 email digest delivered to beta user inbox
- Full Phase 1+2+3 regression sweep green
- Note: 60% directional accuracy can only be confirmed ~30 days after signals start (Week 18). Phase 3 exit validates the measurement infrastructure, not the accuracy outcome.

---

## Feature Format
Each feature: Feature ID · What it does (1 sentence) · Acceptance check · Time estimate · Dependencies

---

## Week 11 — Bull/Bear Debate Agents + UI

### W11.1 · Signal schemas: BullCase, BearCase, DebateResult Pydantic models
Wire the data contracts for the Bull/Bear debate pipeline.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.models.signal_schemas import BullCase, BearCase, DebateResult
b = BullCase(ticker='AAPL', thesis='Strong moat', catalysts=['Q2 earnings', 'iPhone cycle'], risk_dismissal='China risk priced in', conviction=0.72)
bear = BearCase(ticker='AAPL', thesis='Margin compression', risks=['China exposure', 'Regulatory'], bull_rebuttal='Service revenue offsets', conviction=0.58)
d = DebateResult(ticker='AAPL', bull_summary='Upside from services', bear_summary='Hardware peak', consensus_reached=True, summary='Bull case dominates on earnings trajectory', conviction=0.72)
print('bull conviction:', b.conviction, 'debate consensus:', d.consensus_reached)
"
→ prints 'bull conviction: 0.72 debate consensus: True'
```
**Estimate**: 1h
**Dependencies**: none

---

### W11.2 · Bull Researcher Agent (`src/agents/bull.py`)
LLM agent (Claude Sonnet 4.6) that constructs the strongest bullish case from 5 analyst outputs.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.agents.bull import run_bull_agent
import asyncio
mock_state = {
    'ticker': 'AAPL',
    'fundamental_output': {'competitive_position': 'Strong moat', 'revenue_growth_3yr': '8% CAGR', 'confidence': 8},
    'technical_output': {'trend': 'bullish', 'rsi_14': 55.2, 'confidence': 7},
    'news_output': {'dominant_sentiment': 'positive', 'confidence': 6},
    'sentiment_output': {'social_momentum': 'stable', 'confidence': 5},
    'pattern_output': {'pattern_implication': 'bullish', 'confidence': 7},
    'reflection_context': '',
}
r = asyncio.run(run_bull_agent(mock_state))
assert 0.0 <= r.conviction <= 1.0, f'conviction out of range: {r.conviction}'
assert len(r.catalysts) >= 1
print('conviction:', round(r.conviction, 2), 'catalysts:', r.catalysts[0])
"
→ prints conviction: <float in [0,1]> catalysts: <first catalyst string>
```
**Estimate**: 2h
**Dependencies**: W11.1

---

### W11.3 · Bear Researcher Agent (`src/agents/bear.py`)
LLM agent that constructs the strongest bearish case from 5 analyst outputs.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.agents.bear import run_bear_agent
import asyncio
mock_state = {
    'ticker': 'AAPL',
    'fundamental_output': {'red_flags': ['Margin pressure Q2'], 'confidence': 8},
    'technical_output': {'trend': 'bullish', 'rsi_14': 72.5, 'confidence': 7},
    'news_output': {'dominant_sentiment': 'mixed', 'confidence': 5},
    'sentiment_output': {'social_momentum': 'decelerating', 'confidence': 4},
    'pattern_output': {'pattern_implication': 'neutral', 'confidence': 5},
    'reflection_context': '',
}
r = asyncio.run(run_bear_agent(mock_state))
assert 0.0 <= r.conviction <= 1.0
assert len(r.risks) >= 1
print('conviction:', round(r.conviction, 2), 'top risk:', r.risks[0])
"
→ prints conviction: <float in [0,1]> top risk: <first risk string>
```
**Estimate**: 1.5h
**Dependencies**: W11.1

---

### W11.4 · Debate Reflection Agent (`src/agents/debate_reflection.py`)
LLM agent that adjudicates the Bull/Bear outputs, identifies logical gaps, and returns a consensus determination.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.agents.debate_reflection import run_debate_reflection
from src.models.signal_schemas import BullCase, BearCase
import asyncio
bull = BullCase(ticker='AAPL', thesis='Services growth accelerating', catalysts=['Q2 earnings May 28'], risk_dismissal='China = 10% of sales, manageable', conviction=0.75)
bear = BearCase(ticker='AAPL', thesis='Hardware upgrade cycle slowing', risks=['China ban risk', 'Antitrust'], bull_rebuttal='Services cushion not guaranteed', conviction=0.60)
r = asyncio.run(run_debate_reflection(bull, bear))
assert isinstance(r.consensus_reached, bool)
assert len(r.summary) > 50
assert 0.0 <= r.conviction <= 1.0
print('consensus:', r.consensus_reached, 'summary_len:', len(r.summary))
"
→ prints consensus: True/False summary_len: >50
```
**Estimate**: 2h
**Dependencies**: W11.2, W11.3

---

### W11.5 · POST /api/v1/debate endpoint
Accepts `{"ticker": "AAPL"}`, fetches latest research report, runs Bull+Bear in parallel then Debate Reflection; returns DebateResult JSON.

**Acceptance**:
```
# Server running (uvicorn main:app --port 8000); AAPL has been researched previously
curl -s -X POST http://localhost:8000/api/v1/debate \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('consensus:', d['consensus_reached']); print('summary_chars:', len(d['summary']))"
→ prints consensus: True or False; summary_chars: >50
(Uses latest AAPL report from DB; completes in <60s)
```
**Estimate**: 2h
**Dependencies**: W11.4

---

### W11.6 · Debate transcript section on research report UI
Adds a collapsible "Bull/Bear Debate" section to `GapAnalyzer.tsx`; "Generate Debate" button calls `/api/v1/debate`; shows bull thesis, bear thesis, and consensus badge on completion.

**Acceptance**:
```
# Frontend running (npm run dev in frontend/); backend running
Open http://localhost:3000 → run AAPL research → report renders →
→ "Bull/Bear Debate" section visible below synthesis section
→ "Generate Debate" button present
→ Clicking button shows loading state then populates:
    · Bull thesis summary
    · Bear thesis summary
    · Consensus badge (green="Consensus: Bullish" / red="Consensus: Bearish" / gray="Split")
→ "See full transcript" accordion expands to full summary text
→ No console errors
```
**Estimate**: 2.5h
**Dependencies**: W11.5

---

## Week 12 — Risk Agent + Signal Output + Post-Mortem Job

### W12.1 · SignalOutput + PostMortem schemas + idempotent DB migration
Add `src/models/signal_schemas.py` (add SignalOutput and PostMortem models); add `pandas-market-calendars>=0.22` and `scipy>=1.11` to `requirements.txt`; extend `src/db/schema.py` with idempotent `run_migrations()` that adds 6 missing columns to `signals` and `last_research_at` to `watchlist` only if not already present.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.db.schema import run_migrations
run_migrations()   # first run
run_migrations()   # must be idempotent (no error on second run)
import duckdb, os
conn = duckdb.connect(os.getenv('DUCKDB_PATH','./data/quant_terminal.db'), read_only=True)
sig_cols = [r[0] for r in conn.execute(\"SELECT column_name FROM information_schema.columns WHERE table_name='signals'\").fetchall()]
wl_cols  = [r[0] for r in conn.execute(\"SELECT column_name FROM information_schema.columns WHERE table_name='watchlist'\").fetchall()]
conn.close()
for c in ['suggested_position_size','var_95_1d','key_catalysts','risk_flags','debate_transcript','rationale']:
    assert c in sig_cols, f'signals missing: {c}'
assert 'last_research_at' in wl_cols, 'watchlist missing last_research_at'
print('schema migration: idempotent OK; all 7 new columns present')
"
→ prints 'schema migration: idempotent OK; all 7 new columns present'
```
**Estimate**: 1.5h
**Dependencies**: none

---

### W12.2 · Risk Agent: `calculate_risk_metrics()` in `src/agents/risk.py`
Computes Kelly fraction (capped at 25%), 95% historical VaR, CVaR, ATR-based stop-loss, and 2:1 take-profit from price OHLCV data; wraps Kelly with `max(0, min(kelly_full, 0.25))`.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.agents.risk import calculate_risk_metrics
import pandas as pd, numpy as np
rng = np.random.default_rng(42)
n = 800
dates = pd.date_range('2021-01-01', periods=n, freq='B')
close = rng.standard_normal(n).cumsum() + 200
df = pd.DataFrame({
    'close': close,
    'high':  close + rng.uniform(0.5, 2.0, n),
    'low':   close - rng.uniform(0.5, 2.0, n),
    'open':  close + rng.standard_normal(n) * 0.3,
}, index=dates)
r = calculate_risk_metrics(df, signal_direction='BUY')
assert 0.0 <= r['kelly_fraction'] <= 0.25, f'Kelly out of range: {r[\"kelly_fraction\"]}'
assert r['var_95_1d'] > 0, 'VaR must be positive'
assert r['stop_loss_pct'] > 0, 'stop_loss must be positive'
assert r['take_profit_pct'] > r['stop_loss_pct'], 'take_profit must exceed stop_loss (2:1 RR)'
print('kelly:', round(r['kelly_fraction'],4), 'var_95_1d:', round(r['var_95_1d'],4), 'stop:', round(r['stop_loss_pct'],4))
"
→ prints kelly: <0-0.25>, var_95_1d: <positive float>, stop: <positive float>
```
**Estimate**: 3h
**Dependencies**: W12.1 (new dep in requirements.txt)

---

### W12.3 · `generate_signal()` + POST /api/v1/signal endpoint
`src/agents/signal.py` implements `generate_signal(synthesis_report, debate_result, risk_metrics) → SignalOutput` per PRD §6.3 logic; `POST /api/v1/signal` endpoint runs the full pipeline (research → debate → risk → signal), saves to `signals` table, returns `SignalOutput`.

**Acceptance**:
```
# Server running; AAPL has been researched previously
curl -s -X POST http://localhost:8000/api/v1/signal \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL", "include_debate": true}' \
  | python3 -c "
import sys, json
d = json.load(sys.stdin)
assert d['direction'] in ['STRONG_BUY','BUY','HOLD','SELL','STRONG_SELL'], d['direction']
assert 0.0 <= d['conviction'] <= 1.0
assert 0.0 <= d['suggested_position_size'] <= 0.25
print('direction:', d['direction'], 'conviction:', round(d['conviction'],2), 'pos_size:', round(d['suggested_position_size'],4))
"
→ prints direction: <valid direction> conviction: <0-1> pos_size: <0-0.25>
```
**Estimate**: 2h
**Dependencies**: W11.5, W12.2

---

### W12.4 · Signal DuckDB repository + GET /api/v1/signal/latest
`src/db/signal_repo.py` with `save_signal()` and `get_latest_signal(ticker)`; `GET /api/v1/signal/latest?ticker=AAPL` retrieves the most recent signal.

**Acceptance**:
```
# After running W12.3 acceptance check (creates a signal for AAPL):
curl -s "http://localhost:8000/api/v1/signal/latest?ticker=AAPL" \
  | python3 -m json.tool | grep '"direction"'
→ prints "direction": "<DIRECTION>"

# Unknown ticker returns 404:
curl -s -o /dev/null -w "%{http_code}" "http://localhost:8000/api/v1/signal/latest?ticker=ZZZZ"
→ prints 404
```
**Estimate**: 1.5h
**Dependencies**: W12.3

---

### W12.5 · Nightly post-mortem APScheduler job
`src/jobs/postmortem.py` implements `count_trading_days(start, end)` using `pandas_market_calendars` (NYSE calendar) and `nightly_postmortem_job()` that finds signals exactly 30 trading days old, fetches realized returns, generates `PostMortem` records; scheduler wired into FastAPI `lifespan` (start last, shutdown with `wait=False`).

**Acceptance**:
```
source venv/bin/activate && python -c "
import datetime
from src.jobs.postmortem import count_trading_days
# Jan 19 2026 = MLK Day (NYSE holiday). Jan 16 (Fri) is a trading day.
n = count_trading_days(datetime.date(2026, 1, 16), datetime.date(2026, 1, 19))
# Should return 1 (only Jan 16; Jan 19 is holiday and excluded)
assert n == 1, f'Expected 1 trading day (MLK Day excluded), got {n}'
print('Holiday arithmetic: 1 trading day Jan 16-19 2026 (MLK excluded) OK')
"
→ prints 'Holiday arithmetic: 1 trading day Jan 16-19 2026 (MLK excluded) OK'
```
**Estimate**: 3h
**Dependencies**: W12.1, W12.4

---

### W12.6 · Signal card UI on research report page
Adds a "Trading Signal" card to `GapAnalyzer.tsx` below the debate section; card shows direction badge (green=BUY/STRONG_BUY, red=SELL/STRONG_SELL, gray=HOLD), conviction bar, position size %, stop-loss %, take-profit %; wired to `POST /api/v1/signal`.

**Acceptance**:
```
# Frontend + backend running; AAPL signal exists from W12.3
Open http://localhost:3000 → open existing AAPL report →
→ "Trading Signal" card visible below debate section
→ Direction badge shows correct color (green/red/gray)
→ Conviction shown as percentage bar
→ Position size, stop-loss %, take-profit % all visible
→ No console errors
```
**Estimate**: 2h
**Dependencies**: W11.6, W12.3

---

## Week 13 — Watchlist + Notification Infrastructure

### W13.1 · Watchlist DuckDB repository
`src/db/watchlist_repo.py` with `add_to_watchlist(ticker, notes)`, `remove_from_watchlist(ticker)`, `list_watchlist()`, `update_last_research(ticker)` — uses `last_research_at` column added in W12.1.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.db.watchlist_repo import add_to_watchlist, remove_from_watchlist, list_watchlist, update_last_research
add_to_watchlist('TSLA', notes='EV leader')
add_to_watchlist('NVDA')
items = list_watchlist()
tickers = [i['ticker'] for i in items]
assert 'TSLA' in tickers and 'NVDA' in tickers, f'Got: {tickers}'
update_last_research('TSLA')
items2 = list_watchlist()
tsla = next(i for i in items2 if i['ticker'] == 'TSLA')
assert tsla['last_research_at'] is not None
remove_from_watchlist('TSLA')
remove_from_watchlist('NVDA')
print('Watchlist CRUD: OK')
"
→ prints 'Watchlist CRUD: OK'
```
**Estimate**: 1h
**Dependencies**: W12.1

---

### W13.2 · Watchlist API routes
`src/api/routes/watchlist.py` with `POST /api/v1/watchlist`, `DELETE /api/v1/watchlist/{ticker}`, `GET /api/v1/watchlist`, `POST /api/v1/watchlist/{ticker}/research` (re-triggers research + signal, updates `last_research_at`).

**Acceptance**:
```
# Server running
curl -s -X POST http://localhost:8000/api/v1/watchlist \
  -H "Content-Type: application/json" \
  -d '{"ticker": "MSFT", "notes": "cloud leader"}' \
  | python3 -m json.tool | grep '"ticker"'
→ prints "ticker": "MSFT"

curl -s http://localhost:8000/api/v1/watchlist \
  | python3 -c "import sys,json; items=json.load(sys.stdin); print('count:', len([i for i in items if i['ticker']=='MSFT']))"
→ prints count: 1

curl -s -o /dev/null -w "%{http_code}\n" -X DELETE http://localhost:8000/api/v1/watchlist/MSFT
→ prints 204
```
**Estimate**: 2h
**Dependencies**: W13.1, W12.3

---

### W13.3 · Watchlist frontend page (`/watchlist`)
New Next.js page at `/watchlist` showing: ticker table (Ticker, Signal, Conviction%, Days Since Update, Actions), "Add ticker" input, re-run research button per row, remove button; empty-state message "Add tickers to start tracking signals."

**Acceptance**:
```
# Frontend + backend running
Open http://localhost:3000/watchlist →
→ Page renders with "Watchlist" heading and empty state message
→ Typing "AAPL" in add-input and pressing Enter adds AAPL row
→ AAPL row shows last signal direction badge (from signals table, or "No signal yet")
→ "Re-run Research" button on AAPL row triggers research + signal generation
→ "Remove" button removes the row (DELETE API call)
→ No console errors
```
**Estimate**: 3h
**Dependencies**: W13.2, W12.6

---

### W13.4 · Notification preferences API + DuckDB repository
`src/db/notification_repo.py` with `save_preferences()` and `get_preferences()`; `src/api/routes/notifications.py` with `POST /api/v1/notifications/preferences` and `GET /api/v1/notifications/preferences`.

**Acceptance**:
```
curl -s -X POST http://localhost:8000/api/v1/notifications/preferences \
  -H "Content-Type: application/json" \
  -d '{"email_address":"ahmed.hamid@diggit.ae","email_enabled":true,"min_conviction_for_alert":0.6,"digest_time_local":"07:00","timezone":"America/New_York"}' \
  | python3 -m json.tool | grep '"email_address"'
→ prints "email_address": "ahmed.hamid@diggit.ae"

curl -s http://localhost:8000/api/v1/notifications/preferences \
  | python3 -m json.tool | grep '"email_enabled"'
→ prints "email_enabled": true
```
**Estimate**: 2h
**Dependencies**: W12.1

---

### W13.5 · Unsubscribe endpoint (CAN-SPAM compliance)
`GET /api/v1/notifications/unsubscribe?token=<signed_token>` validates HMAC-signed token and sets `email_enabled=False`; `generate_unsubscribe_token(email)` creates a signed token; all digest emails include a `List-Unsubscribe` header and a `?unsubscribe=<token>` link in the body.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.jobs.digest import generate_unsubscribe_token, verify_unsubscribe_token
token = generate_unsubscribe_token('ahmed.hamid@diggit.ae')
assert len(token) > 20, 'token too short'
email = verify_unsubscribe_token(token)
assert email == 'ahmed.hamid@diggit.ae', f'got: {email}'
print('Unsubscribe token round-trip: OK')
"
→ prints 'Unsubscribe token round-trip: OK'
```
**Estimate**: 1h
**Dependencies**: W13.4

---

## Week 14 — Email Digest + Webhook + Signal Accuracy + Polish
*(Email digest moved from W13 to W14: validate signal quality with watchlist first, then amplify via push)*

### W14.1 · Webhook push with SSRF protection + HMAC signing
`src/jobs/webhook.py` implements `is_safe_webhook_url(url)` (HTTPS-only; resolves hostname to IP at socket level; blocks RFC 1918, loopback, link-local, and 169.254.x.x metadata ranges) and `async push_webhook(user, signal, previous)` with HMAC-SHA256 signature and `httpx` client (`trust_env=False`); signature verified with `hmac.compare_digest` to prevent timing attacks.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.jobs.webhook import is_safe_webhook_url
# All of these must be blocked:
assert not is_safe_webhook_url('http://192.168.1.1/hook'),     'RFC 1918 must be blocked'
assert not is_safe_webhook_url('https://10.0.0.1/hook'),       '10.x range must be blocked'
assert not is_safe_webhook_url('http://localhost/hook'),        'localhost must be blocked'
assert not is_safe_webhook_url('https://127.0.0.1/hook'),      'loopback must be blocked'
assert not is_safe_webhook_url('https://169.254.169.254/hook'),'AWS metadata must be blocked'
assert not is_safe_webhook_url('http://httpbin.org/post'),     'HTTP (not HTTPS) must be blocked'
# HTTPS public domain should pass (may skip if DNS unavailable in env):
try:
    result = is_safe_webhook_url('https://httpbin.org/post')
    print('httpbin.org (public HTTPS):', 'allowed' if result else 'blocked (DNS resolved to private IP?)')
except Exception as e:
    print('DNS check skipped:', e)
print('SSRF protection: 6/6 blocked cases verified')
"
→ prints 'SSRF protection: 6/6 blocked cases verified'
```
**Estimate**: 2.5h
**Dependencies**: W13.4

---

### W14.2 · Signal accuracy endpoints
`GET /api/v1/signal/accuracy?ticker=AAPL&days_forward=30` queries `post_mortems` table; returns `{"accuracy": null, "graded_count": 0, "message": "No graded signals yet"}` when count=0; `GET /api/v1/accuracy/dashboard?days=90` returns aggregate stats across all tickers.

**Acceptance**:
```
# No post-mortems yet (first run): null guard
curl -s "http://localhost:8000/api/v1/signal/accuracy?ticker=AAPL" \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('graded_count:', d['graded_count']); assert d['graded_count'] == 0"
→ prints graded_count: 0 (no assertion error)

curl -s "http://localhost:8000/api/v1/accuracy/dashboard?days=90" \
  | python3 -m json.tool | grep -E '"total_signals"|"graded_signals"'
→ prints total_signals and graded_signals keys (both 0)
```
**Estimate**: 2h
**Dependencies**: W12.4, W12.5

---

### W14.3 · POST /api/v1/notifications/test-webhook + webhook_url in notification prefs
Add `webhook_url` and `webhook_secret` fields to `NotificationPreferences` schema (W13.4 model extension); `POST /api/v1/notifications/test-webhook` sends a test payload to configured webhook URL, returns `{"status_code": N, "response_body": "..."}`.

**Acceptance**:
```
# Set webhook URL to httpbin.org (public echo service)
curl -s -X POST http://localhost:8000/api/v1/notifications/preferences \
  -H "Content-Type: application/json" \
  -d '{"email_address":"ahmed.hamid@diggit.ae","email_enabled":true,"min_conviction_for_alert":0.6,"digest_time_local":"07:00","timezone":"America/New_York","webhook_url":"https://httpbin.org/post","webhook_secret":"test_secret_xyz"}'

curl -s -X POST http://localhost:8000/api/v1/notifications/test-webhook \
  | python3 -m json.tool | grep '"status_code"'
→ prints "status_code": 200
(requires internet access; httpbin.org returns 200 for any POST)
```
**Estimate**: 1.5h
**Dependencies**: W14.1, W13.4

---

### W14.4 · Signal accuracy + settings frontend pages
New Next.js page `/signals` shows accuracy stats card (directional accuracy %, total signals, graded signals — or "No graded signals yet" placeholder); `/settings` page has email toggle + address + conviction threshold slider + webhook URL + secret + "Test Webhook" button.

**Acceptance**:
```
# Frontend + backend running
Open http://localhost:3000/signals →
→ Accuracy stats card renders
→ Shows "No graded signals yet" or a percentage if data exists
→ No console errors

Open http://localhost:3000/settings →
→ Email enabled toggle visible + email address input
→ Conviction threshold slider (0.0 to 1.0)
→ Webhook URL + secret inputs
→ "Test Webhook" button (calls POST /api/v1/notifications/test-webhook)
→ Save button persists prefs via POST /api/v1/notifications/preferences
→ No console errors
```
**Estimate**: 3h
**Dependencies**: W14.2, W14.3, W13.3

---

### W14.5 · Full Phase 1 + Phase 2 + Phase 3 regression sweep
Re-run every acceptance check from W1.1 through W14.4; log all results to `docs/decisions.md`; fix any reds before declaring Phase 3 complete; emit 50+ signals across S&P 500 tickers to start the 30-day accuracy measurement clock.

**Acceptance**:
```
bash scripts/phase1-regression.sh        # Phase 1 all checks
# + manual spot-checks of W7.1–W10.4 (Phase 2)
# + all W11.1–W14.4 checks above

# Emit signals for accuracy tracking (run once to start the clock):
source venv/bin/activate && python -c "
import asyncio, httpx
TICKERS = ['AAPL','NVDA','MSFT','TSLA','JPM','XOM','KO','UNH','BA','DIS',
           'GOOGL','AMZN','META','NFLX','INTC','AMD','WMT','JNJ','PG','GE',
           'V','MA','PYPL','SQ','COIN','HOOD','PLTR','RBLX','U','SNAP']
async def emit_signals():
    async with httpx.AsyncClient(timeout=120) as c:
        for t in TICKERS[:10]:  # first 10 in < 2 min
            try:
                r = await c.post('http://localhost:8000/api/v1/signal', json={'ticker': t})
                print(t, r.status_code)
            except Exception as e:
                print(t, 'ERROR:', e)
asyncio.run(emit_signals())
"
→ 10+ tickers return 200; all results logged in docs/decisions.md
```
**Estimate**: 2h
**Dependencies**: W11.1–W14.4

---

### W14.6 · Email HTML template + `render_digest_email()`
`src/jobs/digest.py` implements `render_digest_email(email, changes, unsubscribe_token) → html` producing a CAN-SPAM compliant email with: signal changes table, conviction deltas, links to reports, unsubscribe link, physical address footer.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.jobs.digest import render_digest_email
changes = [
    {'ticker': 'AAPL', 'old_direction': 'HOLD', 'new_direction': 'BUY', 'conviction': 0.72, 'signal_id': 1},
    {'ticker': 'NVDA', 'old_direction': 'BUY', 'new_direction': 'STRONG_BUY', 'conviction': 0.85, 'signal_id': 2},
]
html = render_digest_email(
    email='ahmed.hamid@diggit.ae',
    changes=changes,
    unsubscribe_token='test_token_abc123'
)
assert 'AAPL' in html
assert 'NVDA' in html
assert '/notifications/unsubscribe' in html, 'missing unsubscribe link'
assert len(html) > 500
print('Email rendered:', len(html), 'chars; AAPL present:', 'AAPL' in html)
"
→ prints 'Email rendered: N chars; AAPL present: True'
```
**Estimate**: 2h
**Dependencies**: W13.5

---

### W14.7 · Daily digest APScheduler job + POST /api/v1/notifications/test-digest
`src/jobs/digest.py` adds `daily_digest_job()` (queries watchlist for signal changes in last 24h, sends via Resend SDK with `List-Unsubscribe` header, logs to `notification_log`); scheduler wires it to 7:00am ET Monday-Friday in `lifespan`; `POST /api/v1/notifications/test-digest` sends a test email immediately.

**Acceptance**:
```
# Verify digest payload builder (does not require RESEND_API_KEY)
source venv/bin/activate && python -c "
from src.jobs.digest import build_digest_payload
changes = [{'ticker':'AAPL','old_direction':'HOLD','new_direction':'BUY','conviction':0.72,'signal_id':1}]
payload = build_digest_payload('ahmed.hamid@diggit.ae', changes, unsubscribe_token='tok_abc')
assert 'html' in payload or 'subject' in payload
assert payload.get('headers', {}).get('List-Unsubscribe'), 'missing List-Unsubscribe header'
print('Digest payload built OK; List-Unsubscribe header present')
"
→ prints 'Digest payload built OK; List-Unsubscribe header present'

# With RESEND_API_KEY set:
curl -s -X POST http://localhost:8000/api/v1/notifications/test-digest \
  -H "Content-Type: application/json" \
  -d '{"email": "ahmed.hamid@diggit.ae"}' \
  | python3 -m json.tool | grep '"sent"'
→ prints "sent": true
```
**Estimate**: 2.5h
**Dependencies**: W14.6, W13.4

---

## Phase 3 Exit Criteria (from BRD §5.1)

- Full regression sweep W1.1–W14.5 all green ✓ W14.5
- Signal infrastructure working: POST /signal emits valid SignalOutput ✓ W12.3
- Post-mortem job boots and runs (first real results in ~30 days) ✓ W12.5
- At least 1 email digest delivered to beta user inbox ✓ W14.7
- Webhook push sends correctly with valid HMAC signature ✓ W14.1, W14.3
- Signal accuracy measurement started: 30+ signals emitted ✓ W14.5
- **Note**: 60% directional accuracy (BRD target) measurable ~30 days after Phase 3 ships (Week 18). Phase 3 exit validates infrastructure, not outcome.

---

## Decision Audit Trail (autoplan 2026-06-01)

| # | Phase | Decision | Classification | Principle | Rationale | Rejected |
|---|-------|----------|----------------|-----------|-----------|---------|
| 1 | CEO | Debate result stored in signals.debate_transcript only | Mechanical | P5 explicit | In-memory chaining is adequate for MVP (5-10 users); no mid-request resume needed | Persist to research_reports (over-engineered for MVP) |
| 2 | Eng | Schema migration: idempotent column-existence check | Mechanical | P5 explicit | DuckDB throws Binder Error if column already exists; guard prevents startup crash | Run ALTER TABLE unconditionally |
| 3 | Eng | pandas_market_calendars for trading day arithmetic | Mechanical | P1 completeness | Naive timedelta ignores NYSE holidays; wrong post-mortem grading corrupts accuracy tracking | timedelta(days=30) |
| 4 | Eng | List-Unsubscribe header + /unsubscribe endpoint in email digest | Mechanical | P1 completeness | CAN-SPAM compliance required; Resend.com suspends accounts for bulk sends without unsubscribe | HTML-only unsubscribe |
| 5 | Eng | Socket-level IP check + trust_env=False in webhook SSRF guard | Mechanical | P5 explicit | DNS rebinding bypasses hostname-only check; trust_env prevents proxy redirect attacks | Hostname-only check |
| 6 | Eng | APScheduler: start last in lifespan, shutdown(wait=False) | Mechanical | P5 explicit | Starting before init_db() causes missing-table crash; wait=False enables clean shutdown | Module-level scheduler start |
| 7 | Eng | Accuracy endpoint: null guard returning {"accuracy": null, "graded_count": 0} | Mechanical | P3 pragmatic | Division by zero crashes endpoint on launch day; null response is user-informative | Return 0.0 accuracy |
| 8 | CEO | Keep watchlist + email digest in Phase 3 per PRD | User Challenge surfaced | — | CEO subagent suggested moving to Month 4; PRD explicitly scopes to Phase 3 | See gate below |

**Taste Decision for review:**
- T1: Debate result storage — eng preferred persisting to `research_reports` for crash resilience; I chose in-memory only (signals.debate_transcript on success). For 5-10 beta users at MVP, a failed signal generation = user retries. If this becomes a reliability concern at scale, add a `debate_results` table post-MVP.

**User Challenge (resolved at gate):**
- UC1: CEO subagent recommended moving watchlist + email digest to Month 4. User chose to keep watchlist in W13 (validate signals with watchlist first) and move email digest to W14 (amplify only after one week of watchlist validation). Partial acceptance of CEO concern.

---

## Total Estimates by Week

| Week | Features | Hours |
|------|----------|-------|
| W11 | W11.1–W11.6 (6 features) | ~11h |
| W12 | W12.1–W12.6 (6 features) | ~13h |
| W13 | W13.1–W13.5 (5 features — watchlist + notification infra) | ~9h |
| W14 | W14.1–W14.7 (7 features — email + webhook + accuracy + sweep) | ~16h |
| **Total** | **24 features** | **~49h** |
