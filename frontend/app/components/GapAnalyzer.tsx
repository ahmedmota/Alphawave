"use client";

import Link from "next/link";
import { useState } from "react";

// ── Types ──────────────────────────────────────────────────────────────────

interface DebateResult {
  ticker: string;
  bull_summary: string;
  bear_summary: string;
  consensus_reached: boolean;
  summary: string;
  conviction: number;
}

type SignalDirection = "STRONG_BUY" | "BUY" | "HOLD" | "SELL" | "STRONG_SELL";

interface SignalOutput {
  id: number;
  ticker: string;
  direction: SignalDirection;
  conviction: number;
  suggested_position_size: number;
  stop_loss_pct: number;
  take_profit_pct: number;
  var_95_1d: number;
  kelly_fraction: number;
  key_catalysts: string[];
  risk_flags: string[];
  debate_transcript: string | null;
  rationale: string;
}


interface ResearchGap {
  category: string;
  severity: "HIGH" | "MEDIUM" | "LOW";
  excerpt: string;
  source_ref: string;
  what_to_check: string;
}

interface RedFlag {
  flag: string;
  source_ref: string;
  severity: "HIGH" | "MEDIUM";
}

interface ResearchReport {
  ticker: string;
  timestamp: string;
  gaps_detected: ResearchGap[];
  coverage_score: number;
  red_flags: RedFlag[];
  what_to_investigate_next: string[];
  directional_view?: { direction: "BULLISH" | "BEARISH" | "NEUTRAL"; conviction: number };
  reflection_context?: string;
  pattern_detected?: string | null;
  pattern_implication?: string | null;
  pattern_confidence?: number | null;
}

// ── Helpers ────────────────────────────────────────────────────────────────

const SEVERITY_STYLES: Record<string, string> = {
  HIGH:   "bg-red-700    text-white",
  MEDIUM: "bg-amber-600  text-white",
  LOW:    "bg-gray-500   text-white",
};

const DIRECTION_STYLES: Record<string, string> = {
  BULLISH: "text-emerald-700",
  BEARISH: "text-red-700",
  NEUTRAL: "text-gray-600",
};

const IMPLICATION_STYLES: Record<string, string> = {
  bullish: "text-emerald-700",
  bearish: "text-red-700",
  neutral: "text-gray-600",
  unclear: "text-gray-400",
};

function pct(n: number) { return `${Math.round(n * 100)}%`; }

// ── Sub-components ─────────────────────────────────────────────────────────

function SeverityBadge({ s }: { s: string }) {
  return (
    <span className={`inline-block px-2 py-0.5 text-xs font-semibold rounded tracking-wide ${SEVERITY_STYLES[s] ?? SEVERITY_STYLES.LOW}`}>
      {s}
    </span>
  );
}

function GapCard({ gap }: { gap: ResearchGap }) {
  return (
    <div className="gap-card border border-gray-200 rounded-lg p-5 space-y-3">
      <div className="flex items-start gap-3">
        <SeverityBadge s={gap.severity} />
        <h3 className="font-semibold text-sm leading-snug">{gap.category}</h3>
      </div>
      <blockquote className="border-l-2 border-gray-300 pl-3 text-sm text-gray-700 italic leading-relaxed">
        &ldquo;{gap.excerpt}&rdquo;
      </blockquote>
      <p className="text-xs font-mono text-gray-500 bg-gray-50 rounded px-2 py-1 inline-block">
        {gap.source_ref}
      </p>
      <div className="text-sm text-gray-800">
        <span className="font-medium">→ Verify: </span>
        {gap.what_to_check}
      </div>
    </div>
  );
}

function CoverageBar({ score }: { score: number }) {
  return (
    <div className="flex items-center gap-3">
      <div className="flex-1 h-1.5 bg-gray-200 rounded-full overflow-hidden">
        <div
          className="h-full bg-gray-800 rounded-full transition-all"
          style={{ width: pct(score) }}
        />
      </div>
      <span className="text-sm font-semibold tabular-nums">{pct(score)}</span>
    </div>
  );
}

// ── Main component ─────────────────────────────────────────────────────────

export default function GapAnalyzer() {
  const [ticker, setTicker]         = useState("");
  const [loading, setLoading]       = useState(false);
  const [result,  setResult]        = useState<ResearchReport | null>(null);
  const [error,   setError]         = useState<string | null>(null);
  const [ran,     setRan]           = useState("");
  const [debate,  setDebate]        = useState<DebateResult | null>(null);
  const [debateLoading, setDebateLoading] = useState(false);
  const [debateExpanded, setDebateExpanded] = useState(false);
  const [signal, setSignal]         = useState<SignalOutput | null>(null);
  const [signalLoading, setSignalLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const t = ticker.trim().toUpperCase();
    if (!t) return;

    setLoading(true);
    setResult(null);
    setError(null);

    try {
      const res = await fetch("/api/research", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ticker: t }),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error((body as { detail?: string }).detail ?? `HTTP ${res.status}`);
      }

      const data: ResearchReport = await res.json();
      setResult(data);
      setRan(t);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  async function handleSignal() {
    if (!ran) return;
    setSignalLoading(true);
    setSignal(null);
    try {
      const res = await fetch("/api/signal", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ticker: ran, include_debate: true }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error((body as { detail?: string }).detail ?? `HTTP ${res.status}`);
      }
      setSignal(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signal generation failed");
    } finally {
      setSignalLoading(false);
    }
  }

  async function handleDebate() {
    if (!ran) return;
    setDebateLoading(true);
    setDebate(null);
    try {
      const res = await fetch("/api/debate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ticker: ran }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error((body as { detail?: string }).detail ?? `HTTP ${res.status}`);
      }
      setDebate(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Debate failed");
    } finally {
      setDebateLoading(false);
    }
  }

  const high   = result?.gaps_detected.filter(g => g.severity === "HIGH")   ?? [];
  const medium = result?.gaps_detected.filter(g => g.severity === "MEDIUM") ?? [];
  const low    = result?.gaps_detected.filter(g => g.severity === "LOW")    ?? [];

  return (
    <div className="min-h-screen bg-white">
      {/* Header */}
      <header className="no-print border-b border-gray-200 px-6 py-4">
        <div className="max-w-3xl mx-auto flex flex-wrap sm:flex-nowrap items-center justify-between gap-y-2">
          <div className="flex items-center gap-4 min-w-0">
            <div>
              <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">AI Quant</p>
              <h1 className="text-lg font-bold leading-tight whitespace-nowrap">Research Terminal</h1>
            </div>
            <nav className="hidden sm:flex items-center gap-3 text-xs text-gray-500">
              <Link href="/history" className="hover:text-gray-900 transition-colors">History</Link>
              <Link href="/watchlist" className="hover:text-gray-900 transition-colors">Watchlist</Link>
              <Link href="/backtest" className="hover:text-gray-900 transition-colors">Backtest</Link>
              <Link href="/signals" className="hover:text-gray-900 transition-colors">Signals</Link>
              <Link href="/settings" className="hover:text-gray-900 transition-colors">Settings</Link>
            </nav>
          </div>
          <form onSubmit={handleSubmit} className="flex gap-2 shrink-0">
            <input
              type="text"
              value={ticker}
              onChange={e => setTicker(e.target.value.toUpperCase())}
              placeholder="Ticker — e.g. AAPL"
              maxLength={6}
              required
              className="w-36 border border-gray-300 rounded px-3 py-1.5 text-sm font-mono
                         focus:outline-none focus:ring-1 focus:ring-gray-800 focus:border-gray-800
                         placeholder:text-gray-400"
            />
            <button
              type="submit"
              disabled={loading || !ticker.trim()}
              className="px-4 py-1.5 bg-gray-900 text-white text-sm rounded
                         hover:bg-gray-700 disabled:opacity-40 transition-colors"
            >
              {loading ? "Analysing…" : "Analyse"}
            </button>
          </form>
        </div>
      </header>

      <main className="max-w-3xl mx-auto px-6 py-8">

        {/* Idle state */}
        {!loading && !result && !error && (
          <div className="text-center py-20 text-gray-400 no-print">
            <p className="text-4xl mb-3">⌕</p>
            <p className="text-sm">Enter a ticker above to run a full 5-agent research report.</p>
            <p className="text-xs mt-1">Powered by SEC EDGAR + Technical + News + Sentiment + Pattern · ~150 s per report</p>
          </div>
        )}

        {/* Loading */}
        {loading && (
          <div className="text-center py-20 text-gray-500 no-print">
            <div className="inline-block w-5 h-5 border-2 border-gray-300 border-t-gray-800 rounded-full animate-spin mb-4" />
            <p className="text-sm">Running 5-agent research pipeline…</p>
            <p className="text-xs mt-1 text-gray-400">Fundamental · Technical · News · Sentiment · Pattern — ~150 s</p>
          </div>
        )}

        {/* Error */}
        {error && !loading && (
          <div className="border border-red-200 bg-red-50 rounded-lg px-5 py-4 no-print">
            <p className="text-sm font-semibold text-red-700 mb-1">Analysis failed</p>
            <p className="text-sm text-red-600">
              {error.includes("pipeline failed") || error.includes("see server logs")
                ? "Could not complete the analysis. Please check that the ticker symbol is valid and try again."
                : error}
            </p>
          </div>
        )}

        {/* Report */}
        {result && !loading && (
          <article className="space-y-8">

            {/* Report header */}
            <div className="flex items-start justify-between border-b border-gray-200 pb-5">
              <div>
                <h2 className="text-2xl font-bold">{ran}</h2>
                <p className="text-sm text-gray-500 mt-0.5">
                  Research Report · {result.gaps_detected.length} gaps detected
                </p>
                <Link
                  href={`/backtest?ticker=${ran}`}
                  className="inline-flex items-center gap-1 mt-2 text-xs font-medium
                             text-gray-600 border border-gray-300 rounded px-2.5 py-1
                             hover:bg-gray-100 hover:border-gray-400 transition-colors no-print"
                >
                  Run Backtest →
                </Link>
              </div>
              {result.directional_view && (
                <div className="text-right">
                  <p className={`text-lg font-bold ${DIRECTION_STYLES[result.directional_view.direction]}`}>
                    {result.directional_view.direction}
                  </p>
                  <p className="text-xs text-gray-400">
                    {pct(result.directional_view.conviction)} conviction
                  </p>
                </div>
              )}
            </div>

            {/* Coverage score */}
            <div>
              <p className="text-xs uppercase tracking-widest text-gray-400 font-medium mb-2">
                5-Category Coverage
              </p>
              <CoverageBar score={result.coverage_score} />
              <p className="text-xs text-gray-400 mt-1">
                Management · Debt · Going-concern · Concentration · Litigation
              </p>
            </div>

            {/* Pattern analysis */}
            {(result.pattern_detected || result.pattern_implication) && (
              <section className="border border-gray-200 rounded-lg p-5 space-y-2">
                <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
                  Chart Pattern
                </p>
                <div className="flex items-center gap-3">
                  {result.pattern_detected ? (
                    <span className="font-semibold text-sm">{result.pattern_detected}</span>
                  ) : (
                    <span className="text-sm text-gray-400 italic">No clear pattern</span>
                  )}
                  {result.pattern_implication && (
                    <span className={`text-sm font-medium capitalize ${IMPLICATION_STYLES[result.pattern_implication] ?? IMPLICATION_STYLES.unclear}`}>
                      · {result.pattern_implication}
                    </span>
                  )}
                  {result.pattern_confidence != null && result.pattern_confidence > 0 && (
                    <span className="text-xs text-gray-400 ml-auto">
                      {pct(result.pattern_confidence)} confidence
                    </span>
                  )}
                </div>
              </section>
            )}

            {/* Prior research context */}
            {result.reflection_context && (
              <section className="border border-blue-100 bg-blue-50 rounded-lg p-5">
                <p className="text-xs uppercase tracking-widest text-blue-400 font-medium mb-3">
                  Prior Research Context
                </p>
                <pre className="text-xs text-blue-900 whitespace-pre-wrap font-mono leading-relaxed">
                  {result.reflection_context}
                </pre>
              </section>
            )}

            {/* Bull/Bear Debate */}
            <section className="border border-gray-200 rounded-lg overflow-hidden">
              <div className="flex items-center justify-between px-5 py-4">
                <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
                  Bull / Bear Debate
                </p>
                {!debate && (
                  <button
                    onClick={handleDebate}
                    disabled={debateLoading}
                    className="no-print text-xs font-medium px-3 py-1.5 rounded border border-gray-300 hover:bg-gray-50 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {debateLoading ? "Running debate…" : "Generate Debate"}
                  </button>
                )}
              </div>
              {debate && (
                <div className="px-5 pb-5 space-y-3">
                  <div className="grid grid-cols-2 gap-3">
                    <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3">
                      <p className="text-xs font-semibold text-emerald-700 mb-1">Bull Case</p>
                      <p className="text-sm text-emerald-900 leading-relaxed">{debate.bull_summary}</p>
                    </div>
                    <div className="bg-red-50 border border-red-200 rounded-lg p-3">
                      <p className="text-xs font-semibold text-red-700 mb-1">Bear Case</p>
                      <p className="text-sm text-red-900 leading-relaxed">{debate.bear_summary}</p>
                    </div>
                  </div>
                  <div className={`flex items-center gap-2 text-sm font-medium ${debate.consensus_reached ? "text-emerald-700" : "text-amber-700"}`}>
                    <span>{debate.consensus_reached ? "✓ Consensus reached" : "⚡ Split verdict"}</span>
                    <span className="text-gray-400">·</span>
                    <span className="text-gray-600 font-normal">{pct(debate.conviction)} conviction</span>
                  </div>
                  <button
                    onClick={() => setDebateExpanded(x => !x)}
                    className="text-xs text-gray-500 hover:text-gray-700 underline"
                  >
                    {debateExpanded ? "Hide full transcript" : "See full transcript"}
                  </button>
                  {debateExpanded && (
                    <p className="text-sm text-gray-700 leading-relaxed border-t border-gray-100 pt-3">
                      {debate.summary}
                    </p>
                  )}
                </div>
              )}
            </section>

            {/* Trading Signal */}
            <section className="border border-gray-200 rounded-lg overflow-hidden">
              <div className="flex items-center justify-between px-5 py-4">
                <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
                  Trading Signal
                </p>
                {!signal && (
                  <button
                    onClick={handleSignal}
                    disabled={signalLoading}
                    className="no-print text-xs font-medium px-3 py-1.5 rounded bg-gray-900 text-white hover:bg-gray-700 disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {signalLoading ? "Generating signal…" : "Generate Signal"}
                  </button>
                )}
              </div>
              {signal && (
                <div className="px-5 pb-5 space-y-4">
                  {/* Direction + conviction */}
                  <div className="flex items-center gap-4">
                    <span className={`text-lg font-bold tracking-wide ${
                      signal.direction.includes("BUY")  ? "text-emerald-700" :
                      signal.direction.includes("SELL") ? "text-red-700" :
                      "text-gray-500"
                    }`}>
                      {signal.direction.replace("_", " ")}
                    </span>
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-1">
                        <span className="text-xs text-gray-500">Conviction</span>
                        <span className="text-xs font-semibold tabular-nums">{pct(signal.conviction)}</span>
                      </div>
                      <div className="h-1.5 bg-gray-200 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${
                            signal.direction.includes("BUY")  ? "bg-emerald-500" :
                            signal.direction.includes("SELL") ? "bg-red-500" :
                            "bg-gray-400"
                          }`}
                          style={{ width: pct(signal.conviction) }}
                        />
                      </div>
                    </div>
                  </div>
                  {/* Risk metrics grid */}
                  <div className="grid grid-cols-3 gap-3 text-center">
                    {[
                      { label: "Position Size", value: pct(signal.suggested_position_size) },
                      { label: "Stop Loss",     value: `${signal.stop_loss_pct.toFixed(1)}%` },
                      { label: "Take Profit",   value: `${signal.take_profit_pct.toFixed(1)}%` },
                    ].map(({ label, value }) => (
                      <div key={label} className="bg-gray-50 rounded-lg p-3">
                        <p className="text-xs text-gray-500 mb-1">{label}</p>
                        <p className="text-sm font-semibold tabular-nums">{value}</p>
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-gray-500">
                    VaR(95% 1d): {signal.var_95_1d.toFixed(2)}% · Kelly: {pct(signal.kelly_fraction)}
                  </p>
                </div>
              )}
            </section>

            {/* Gaps by severity */}
            {[
              { label: "High Severity", items: high },
              { label: "Medium Severity", items: medium },
              { label: "Low Severity", items: low },
            ].map(({ label, items }) =>
              items.length > 0 ? (
                <section key={label}>
                  <h3 className="text-xs uppercase tracking-widest text-gray-400 font-medium mb-3">
                    {label} ({items.length})
                  </h3>
                  <div className="space-y-3">
                    {items.map((g, i) => <GapCard key={i} gap={g} />)}
                  </div>
                </section>
              ) : null
            )}

            {/* What to investigate next */}
            {result.what_to_investigate_next.length > 0 && (
              <section>
                <h3 className="text-xs uppercase tracking-widest text-gray-400 font-medium mb-3">
                  Investigation Checklist
                </h3>
                <ol className="space-y-2">
                  {result.what_to_investigate_next.map((item, i) => (
                    <li key={i} className="flex gap-3 text-sm">
                      <span className="text-gray-400 tabular-nums shrink-0">{i + 1}.</span>
                      <span>{item}</span>
                    </li>
                  ))}
                </ol>
              </section>
            )}

            {/* Red flags */}
            {result.red_flags.length > 0 && (
              <section>
                <h3 className="text-xs uppercase tracking-widest text-gray-400 font-medium mb-3">
                  Red Flags
                </h3>
                <div className="space-y-2">
                  {result.red_flags.map((rf, i) => (
                    <div key={i} className="flex items-start gap-2 text-sm">
                      <SeverityBadge s={rf.severity} />
                      <div>
                        <p>{rf.flag}</p>
                        <p className="text-xs font-mono text-gray-400">{rf.source_ref}</p>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Print footer */}
            <div className="border-t border-gray-200 pt-4 text-xs text-gray-400">
              AI Quant Research Terminal · Generated from SEC EDGAR public filings ·
              Not financial advice
            </div>
          </article>
        )}
      </main>
    </div>
  );
}
