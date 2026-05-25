# Beta Onboarding — AI Quant Research Terminal

Welcome to the beta. This guide walks you through your first research session and explains what the output means.

---

## Before you start

Complete the [README.md](README.md) quickstart first. You should have:

- Backend running at `http://localhost:8000`
- Health check returning `{"status": "healthy"}`
- All six required API keys filled in `.env`

---

## Your first research report

### Step 1 — Pick a ticker

Start with a large-cap you know well. AAPL, MSFT, NVDA, and JPM all have good SEC filings coverage.

### Step 2 — Submit the request

```bash
curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}' | python3 -m json.tool
```

On first run for a ticker, expect **60–90 seconds** — the backend is downloading and embedding the SEC 10-K filing. Subsequent runs on the same ticker take **20–40 seconds** because filings are cached.

You'll see log output like:

```
INFO  Fundamental Agent: starting for AAPL
INFO  AAPL 10-K already ingested (46 chunks); skipping
INFO  Technical Agent: AAPL RSI=62.1 MACD_signal=bullish
...
INFO  Synthesis complete — 5 gaps, coverage=0.80
```

### Step 3 — Read the report

The JSON response has these top-level fields:

#### `gaps_detected` — the core output

A list of 3–7 information gaps the agents found across the filing and market data:

```json
{
  "gap_type": "MISSING_DISCLOSURE",
  "description": "10-K Item 1A does not quantify iPhone revenue concentration by geography despite >60% Asia-Pacific manufacturing exposure",
  "source_ref": "10-K FY2025 Item 1A Risk Factors",
  "severity": "HIGH",
  "category": "segment_concentration"
}
```

- `gap_type`: MISSING_DISCLOSURE, VAGUE_LANGUAGE, CONTRADICTORY_SIGNAL, or UNDISCLOSED_RISK
- `source_ref`: the exact filing section or data point this came from — verify it yourself
- `severity`: HIGH / MEDIUM / LOW
- `category`: one of the 5 standard risk categories

**What to do with gaps**: these are starting points for your own research, not conclusions. Each gap tells you *what question to ask*, not the answer.

#### `coverage_score`

Fraction (0.0–1.0) of the 5 standard risk categories with at least one piece of evidence:

1. Management transactions
2. Debt covenants
3. Going-concern language
4. Segment concentration
5. Litigation disclosures

A score of 0.8 means the agents found relevant data in 4 of the 5 categories for this filing. A low score (< 0.4) usually means the 10-K is sparse on that type of disclosure — worth noting.

#### `red_flags`

0–5 items representing genuinely concerning signals (not routine disclosures):

```json
{
  "flag": "Insider selling cluster: CFO sold $12M in stock in the 30 days before the 10-K filing date",
  "source_ref": "SEC Form 4 2025-10-15",
  "severity": "HIGH"
}
```

#### `directional_view`

Aggregate signal from all 5 analysts:

```json
{
  "direction": "BULLISH",
  "conviction": 0.72,
  "rationale": "Strong FCF growth and RSI momentum align; tariff risk partially offset by domestic manufacturing investment"
}
```

- `conviction` 0.0–1.0: below 0.4 means analysts disagree — treat as NEUTRAL
- This is an *aggregate signal*, not investment advice

#### `pattern_detected`

If the Pattern Agent identified a chart pattern, it appears here:

```json
{
  "pattern_detected": "Bull Flag",
  "pattern_implication": "Continuation pattern following strong breakout; measured move to ~$235",
  "pattern_confidence": 0.78
}
```

#### `reflection_context`

Starting in Phase 3 (Week 12+), this field contains a summary of past predictions on this ticker and their outcomes, so the synthesis can reference its own track record.

#### `agent_errors`

If any agent failed (e.g. Reddit is down, news API limit hit), the error appears here but the report is still returned with output from the other agents:

```json
{
  "agent_errors": ["news: NewsAPI rate limit exceeded — fell back to RSS"]
}
```

---

## Using the UI

Open http://localhost:3000 and type a ticker in the search bar. The UI shows the same data as the API response in a more readable layout, including:

- Gap cards with severity colour-coding
- Red flag highlights
- Directional view badge
- Pattern chart if one was detected

---

## Tips for beta users

**Start with tickers you know.** The gaps the agents find are only useful if you can verify them against your own knowledge of the company. A gap you already knew about is a calibration signal — the system is working. A gap you didn't know about warrants further investigation.

**Check the source_ref.** Every gap has a `source_ref`. Pull up that section of the filing on SEC EDGAR and read it yourself. If the agent's characterisation doesn't match what you read, that's a bug — please report it.

**Low coverage_score isn't bad news.** It means the filing is sparse in those categories. Some companies (especially ones in simple industries) genuinely don't have going-concern language or complex segment disclosure. The score reflects the filing, not the agent's effort.

**High conviction doesn't mean high accuracy.** We're in early beta. Treat directional views as one input among many, not a signal to trade on.

---

## Reporting issues

If a gap is hallucinated (claimed fact not in the source_ref), report it with:
1. The ticker
2. The `source_ref` value
3. The sentence in the 10-K you found (or didn't find)
4. What the agent claimed

This helps us calibrate the prompts for the next release.

---

## What's next

Phase 2 (Weeks 7–10) will add backtesting: run a momentum strategy against the ticker's history, see the equity curve, and inject backtest context into the synthesis. Phase 3 (Weeks 11–14) adds the Bull/Bear debate, Risk Agent position sizing, and daily digest emails.
