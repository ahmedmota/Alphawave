# Phase 2 Plan — Backtesting (Weeks 7-10)

**Created**: 2026-05-29
**PRD reference**: §5 (backtesting), §13 (W7-10 build plan)
**Scope**: VectorBT momentum backtesting engine, REST endpoints, backtest dashboard UI, backtest context injection into Synthesis Agent, parameter grid search, comparison table.

---

## Feature Format
Each feature: Feature ID · What it does (1 sentence) · Acceptance check · Time estimate · Dependencies

---

## Week 7 — VectorBT Backend + Backtest Endpoint

### W7.1 · BacktestParameters + BacktestResult Pydantic models
Wire the data contract for all backtest input/output.

**Acceptance**:
```
python -c "
from src.models.backtest_schemas import BacktestParameters, BacktestResult
p = BacktestParameters(ticker='AAPL', lookback_months=12, holding_days=20, entry_threshold=0.0)
print(p.model_dump())
"
→ prints dict with ticker='AAPL', lookback_months=12, holding_days=20, entry_threshold=0.0, initial_capital=100000.0
```
**Estimate**: 1h
**Dependencies**: none

---

### W7.2 · DuckDB backtest repository (save + load)
Persist backtest results to `backtest_results` table and retrieve by ID or latest-for-ticker.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.db.backtest_repo import save_backtest, get_backtest_by_id, get_latest_backtest
from src.models.backtest_schemas import BacktestResult
import uuid
r = BacktestResult(
    ticker='TEST', strategy_type='momentum',
    params={'lookback_months': 12, 'holding_days': 20, 'entry_threshold': 0.0},
    total_return=15.3, annualized_return=7.2, sharpe_ratio=1.1, sortino_ratio=1.3,
    max_drawdown=-8.5, win_rate=0.55, profit_factor=1.4, num_trades=12,
    avg_trade_return=1.2, benchmark_return=10.0, outperformance=5.3,
    equity_curve=[], start_date='2021-01-01', end_date='2024-01-01'
)
bid = save_backtest(r)
loaded = get_backtest_by_id(bid)
print('saved ID:', bid, 'loaded ticker:', loaded.ticker)
latest = get_latest_backtest('TEST', max_age_days=30)
print('latest ticker:', latest.ticker)
"
→ prints 'saved ID: <int> loaded ticker: TEST' and 'latest ticker: TEST'
```
**Estimate**: 1.5h
**Dependencies**: W7.1

---

### W7.3 · Momentum strategy engine (`src/quant/backtest.py`)
Implement `run_momentum_backtest()` using VectorBT 1.0.0: fixed-holding exits via vectorized numpy (nst removed in v1.0.0); return `BacktestResult` with equity curve and all 8 metrics.

**Acceptance**:
```
source venv/bin/activate && python -c "
from src.quant.backtest import run_momentum_backtest
import pandas as pd, numpy as np
dates = pd.date_range('2020-01-01', periods=800, freq='B')
df = pd.DataFrame({'close': np.random.randn(800).cumsum() + 200}, index=dates)
result = run_momentum_backtest(df, lookback_months=12, holding_days=20)
print('sharpe:', round(result.sharpe_ratio, 3))
print('trades:', result.num_trades)
print('equity_curve len:', len(result.equity_curve))
assert result.num_trades > 0
assert len(result.equity_curve) == len(dates)
print('OK')
"
→ prints sharpe, num_trades>0, equity_curve length 800, then 'OK'
```
**Estimate**: 3h
**Dependencies**: W7.1

---

### W7.4 · POST /api/v1/backtest endpoint
Fetch OHLCV from DuckDB (trigger Alpaca ingest if missing), run momentum strategy, persist result, return `BacktestResult` JSON.

**Acceptance**:
```
# Backend running: uvicorn main:app --port 8000
curl -s -X POST http://localhost:8000/api/v1/backtest \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","lookback_months":12,"holding_days":20,"entry_threshold":0.0}' \
  | python3 -m json.tool | grep -E '"sharpe_ratio"|"num_trades"|"id"'
→ prints sharpe_ratio, num_trades (>0), and a numeric id field
```
**Estimate**: 2.5h
**Dependencies**: W7.2, W7.3

---

### W7.5 · GET /api/v1/backtest/{backtest_id} endpoint
Retrieve a previously-run backtest by ID.

**Acceptance**:
```
# Run the POST first to get an ID, e.g. id=1
curl -s http://localhost:8000/api/v1/backtest/1 | python3 -m json.tool | grep '"ticker"'
→ prints "ticker": "AAPL"
```
**Estimate**: 0.5h
**Dependencies**: W7.4

---

## Week 8 — Backtest UI + Context Injection

### W8.1 · Backtest page — parameter controls + metrics cards
Next.js page at `/backtest` with: ticker input (pre-filled via `?ticker=` query param), lookback/holding/entry-threshold sliders, "Run Backtest" button, and 8 metrics cards grid (Total Return, Sharpe, Max Drawdown, Win Rate, Sortino, Profit Factor, # Trades, Outperformance).

**Acceptance**:
```
# Frontend running: npm run dev in frontend/
Open http://localhost:3000/backtest?ticker=AAPL in browser
→ Ticker field pre-filled with "AAPL"
→ Three sliders visible (Lookback 1-24mo, Holding 5-60d, Entry -20% to +20%)
→ Clicking "Run Backtest" calls POST /api/v1/backtest and populates 8 metrics cards
→ No console errors
```
**Estimate**: 4h
**Dependencies**: W7.4

---

### W8.2 · Equity curve chart with buy-and-hold benchmark overlay
Recharts LineChart: strategy equity (blue), buy-and-hold benchmark (gray dashed), using `equity_curve` data from API.

**Acceptance**:
```
After running a backtest via UI:
→ Chart renders below metrics cards showing two lines
→ Hovering tooltip shows date + strategy value + benchmark value
→ Chart is zoomable (use Recharts ReferenceArea or brush component)
```
**Estimate**: 3h
**Dependencies**: W8.1

---

### W8.3 · "Run Backtest" link from research report page
Add a "Backtest this ticker →" button/link to the existing research report page that navigates to `/backtest?ticker=<ticker>`.

**Acceptance**:
```
Open http://localhost:3000 → run research on AAPL → report renders →
→ "Run Backtest →" link/button visible in report header or action bar
→ Clicking navigates to /backtest?ticker=AAPL with field pre-filled
```
**Estimate**: 0.5h
**Dependencies**: W8.1

---

### W8.4 · Backtest context injection into Synthesis Agent
`assemble_synthesis_context()` calls `get_latest_backtest(ticker, max_age_days=30)`; if found, injects `backtest_context` dict into Synthesis prompt per PRD §5.4 template. `SynthesisInput` model gains optional `backtest_context` field.

**Acceptance**:
```
# 1. Run backtest for AAPL via API (POST /api/v1/backtest)
# 2. Immediately run research on AAPL via API (POST /api/v1/research?ticker=AAPL)
# 3. Check the returned report:
curl -s http://localhost:8000/api/v1/research?ticker=AAPL | python3 -m json.tool | grep -i "backtest\|sharpe\|drawdown\|momentum strategy"
→ Synthesis section references backtest results (mentions sharpe, drawdown, or "momentum strategy")
```
**Estimate**: 2h
**Dependencies**: W7.2, W8.1

---

## Week 9 — Grid Search + Comparison Table

### W9.1 · POST /api/v1/backtest/grid endpoint
Accept `{"ticker":"AAPL", "lookback_months":[3,6,9,12], "holding_days":[10,20,30]}` — run all combinations (max 16) using VectorBT vectorized multi-param run, return heatmap matrix: `{"params": [...], "sharpe_matrix": [[...]]}`.

**Acceptance**:
```
curl -s -X POST http://localhost:8000/api/v1/backtest/grid \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","lookback_months":[3,6,12],"holding_days":[10,20,30]}' \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('combos:', len(d['results'])); print('best sharpe:', max(r['sharpe_ratio'] for r in d['results']))"
→ prints 'combos: 9' (3×3) and a numeric best sharpe
Total time: < 120 seconds (verified by /usr/bin/time or curl timer)
```
**Estimate**: 3h
**Dependencies**: W7.3, W7.4

---

### W9.2 · Grid search heatmap modal (frontend)
"Grid Search" button on `/backtest` opens a modal. User picks 2 parameters, clicks run, sees a color-gradient heatmap (rows=lookback, cols=holding, cell=Sharpe). Clicking a cell fills the main parameter sliders with that combination.

**Acceptance**:
```
On /backtest?ticker=AAPL → click "Grid Search" button →
→ Modal opens with parameter selection UI
→ Submit runs grid → heatmap renders as color grid with Sharpe values in cells
→ Clicking best cell closes modal and updates sliders to that combination
```
**Estimate**: 4h
**Dependencies**: W9.1, W8.1

---

### W9.3 · Multi-ticker comparison table (frontend)
A table on `/backtest` showing up to 5 tickers side-by-side with their most recent backtest metrics, sortable by any column.

**Acceptance**:
```
Run backtests for AAPL, NVDA, MSFT via POST /api/v1/backtest (3 calls).
Then open /backtest → "Compare Tickers" section shows a table with all 3 tickers.
→ Table has columns: Ticker, Total Return, Sharpe, Max Drawdown, Win Rate, Outperformance
→ Clicking column header sorts the table by that metric
```
**Estimate**: 3h
**Dependencies**: W8.1, W7.5

---

## Week 10 — Polish + Performance + Edge Cases

### W10.1 · Latency profiling + optimisation (<30s target)
Profile end-to-end backtest latency (data fetch + VectorBT compute + DB write). If P95 > 30s, add async executor offload for blocking VectorBT compute. Add `X-Backtest-Duration-Ms` response header for visibility.

**Acceptance**:
```
# Run 3 backtests and check timing:
for ticker in AAPL NVDA MSFT; do
  time curl -s -X POST http://localhost:8000/api/v1/backtest \
    -H "Content-Type: application/json" \
    -d "{\"ticker\":\"$ticker\",\"lookback_months\":12,\"holding_days\":20,\"entry_threshold\":0.0}" \
    -o /dev/null
done
→ All 3 complete in under 30 seconds wall-clock time
```
**Estimate**: 3h
**Dependencies**: W7.4

---

### W10.2 · Edge case handling (insufficient data, zero trades, all-loss)
Return `422 INSUFFICIENT_DATA` if fewer than 252 trading days available. Handle zero-trade result (all signals blocked). Handle all-loss scenario (profit_factor = 0). Surface warnings in API response.

**Acceptance**:
```
# Insufficient data case:
curl -s -X POST http://localhost:8000/api/v1/backtest \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","lookback_months":36,"start_date":"2024-01-01","end_date":"2024-06-01"}' \
→ Returns 422 with {"detail": {"code": "INSUFFICIENT_DATA", ...}}

# Zero trades case (very high threshold):
curl -s -X POST http://localhost:8000/api/v1/backtest \
  -H "Content-Type: application/json" \
  -d '{"ticker":"AAPL","lookback_months":12,"holding_days":20,"entry_threshold":0.99}' \
→ Returns 200 with num_trades=0 and a warning field "No trades generated with these parameters"
```
**Estimate**: 2h
**Dependencies**: W7.4

---

### W10.3 · Rate limiting for backtest endpoints (30/min per IP)
Add `backtest` to SlowAPI limiter at 30/min (separate from research 10/min). Applies to `/api/v1/backtest` and `/api/v1/backtest/grid`.

**Acceptance**:
```
# Send 31 rapid requests:
for i in $(seq 1 31); do
  curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/api/v1/backtest \
    -H "Content-Type: application/json" \
    -d '{"ticker":"AAPL","lookback_months":12,"holding_days":20,"entry_threshold":0.0}'
done | tail -3
→ Last 1+ responses return 429
```
**Estimate**: 0.5h
**Dependencies**: W7.4

---

### W10.4 · Full Phase 1 + Phase 2 regression sweep
Re-run every W1.1–W10.3 acceptance check; log results to `docs/decisions.md`. Fix any reds before exit gate.

**Acceptance**:
```
bash scripts/phase1-regression.sh  # existing script from Phase 1
# + manual spot-check of W7.1–W10.3 acceptance checks above
→ All checks PASS; results logged in docs/decisions.md
```
**Estimate**: 2h
**Dependencies**: W10.1, W10.2, W10.3

---

## Phase 2 Exit Criteria (from BRD §5.2)
- Backtest execution < 30s consistently (P95) ✓ W10.1
- Synthesis Agent demonstrably references prior backtest results ✓ W8.4
- Users agree "good" backtests look good and "bad" ones look bad (user survey)
- Grid search completes < 2 min ✓ W9.1

---

## Total Estimates by Week
| Week | Features | Hours |
|------|----------|-------|
| W7 | W7.1–W7.5 | ~8.5h |
| W8 | W8.1–W8.4 | ~9.5h |
| W9 | W9.1–W9.3 | ~10h |
| W10 | W10.1–W10.4 | ~7.5h |
| **Total** | **16 features** | **~35.5h** |
