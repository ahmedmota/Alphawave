"use client";

import { useEffect, useState } from "react";
import GridSearchModal from "./GridSearchModal";
import ComparisonTable, {
  type CompactResult,
  loadComparisons,
  saveComparison,
} from "./ComparisonTable";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  Brush,
} from "recharts";

// ── Types ──────────────────────────────────────────────────────────────────

interface EquityPoint {
  date: string;
  value: number;
  benchmark: number;
}

interface BacktestResult {
  id: number;
  ticker: string;
  strategy_type: string;
  params: Record<string, number>;
  total_return: number;
  annualized_return: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown: number;
  win_rate: number;
  profit_factor: number;
  num_trades: number;
  avg_trade_return: number;
  benchmark_return: number;
  outperformance: number;
  equity_curve: EquityPoint[];
  start_date: string;
  end_date: string;
  warning?: string | null;
}

// ── Helpers ────────────────────────────────────────────────────────────────

function fmtPct(n: number, decimals = 1): string {
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(decimals)}%`;
}

function fmtNum(n: number, decimals = 2): string {
  return n.toFixed(decimals);
}

function fmtProfitFactor(pf: number, winRate: number): string {
  // >= 999 is the _safe_float sentinel for inf (no losing trades).
  // pf === 0 with winRate === 1.0 covers legacy DB records stored before the fix.
  if (pf >= 999 || (pf === 0 && winRate === 1.0)) return "∞";
  return fmtNum(pf);
}

// ── Metric card ────────────────────────────────────────────────────────────

interface MetricCardProps {
  label: string;
  value: string;
  positive?: boolean | null;
  sub?: string;
}

function MetricCard({ label, value, positive, sub }: MetricCardProps) {
  const valueColor =
    positive === true
      ? "text-emerald-700"
      : positive === false
      ? "text-red-700"
      : "text-gray-900";

  return (
    <div className="border border-gray-200 rounded-lg p-4 space-y-1">
      <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
        {label}
      </p>
      <p className={`text-2xl font-bold tabular-nums ${valueColor}`}>{value}</p>
      {sub && <p className="text-xs text-gray-400">{sub}</p>}
    </div>
  );
}

// ── Slider ─────────────────────────────────────────────────────────────────

interface SliderProps {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  display: (v: number) => string;
  onChange: (v: number) => void;
}

function Slider({ label, value, min, max, step, display, onChange }: SliderProps) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between">
        <label className="text-sm font-medium text-gray-700">{label}</label>
        <span className="text-sm font-semibold tabular-nums text-gray-900 w-16 text-right">
          {display(value)}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full h-1.5 bg-gray-200 rounded-full appearance-none cursor-pointer
                   [&::-webkit-slider-thumb]:appearance-none
                   [&::-webkit-slider-thumb]:w-4
                   [&::-webkit-slider-thumb]:h-4
                   [&::-webkit-slider-thumb]:rounded-full
                   [&::-webkit-slider-thumb]:bg-gray-900
                   [&::-webkit-slider-thumb]:cursor-pointer"
      />
      <div className="flex justify-between text-xs text-gray-400">
        <span>{display(min)}</span>
        <span>{display(max)}</span>
      </div>
    </div>
  );
}

// ── Equity curve chart ─────────────────────────────────────────────────────

function fmtDollar(n: number): string {
  if (n >= 1_000_000) return `$${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `$${(n / 1_000).toFixed(0)}k`;
  return `$${n.toFixed(0)}`;
}

interface ChartTooltipPayloadEntry {
  name: string;
  value: number;
  color: string;
}

interface ChartTooltipProps {
  active?: boolean;
  payload?: ChartTooltipPayloadEntry[];
  label?: string;
}

function CustomTooltip({ active, payload, label }: ChartTooltipProps) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="bg-white border border-gray-200 rounded-lg px-3 py-2 shadow-sm text-xs space-y-1">
      <p className="font-medium text-gray-500">{label}</p>
      {payload.map((entry) => (
        <p key={entry.name} style={{ color: entry.color }}>
          {entry.name}: {fmtDollar(entry.value)}
        </p>
      ))}
    </div>
  );
}

function thinData(points: EquityPoint[], maxPoints = 300): EquityPoint[] {
  if (points.length <= maxPoints) return points;
  const step = Math.ceil(points.length / maxPoints);
  return points.filter((_, i) => i % step === 0 || i === points.length - 1);
}

function EquityChart({ curve }: { curve: EquityPoint[] }) {
  const data = thinData(curve);
  return (
    <div className="border border-gray-200 rounded-lg p-4">
      <p className="text-xs uppercase tracking-widest text-gray-400 font-medium mb-4">
        Equity Curve
      </p>
      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={data} margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: "#9ca3af" }}
            tickLine={false}
            axisLine={false}
            interval="preserveStartEnd"
          />
          <YAxis
            tickFormatter={fmtDollar}
            tick={{ fontSize: 10, fill: "#9ca3af" }}
            tickLine={false}
            axisLine={false}
            width={52}
          />
          <Tooltip content={<CustomTooltip />} />
          <Legend
            wrapperStyle={{ fontSize: 11, paddingTop: 8 }}
            formatter={(value: string) =>
              value === "value" ? "Strategy" : "Buy & Hold"
            }
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#1d4ed8"
            strokeWidth={1.5}
            dot={false}
            name="value"
          />
          <Line
            type="monotone"
            dataKey="benchmark"
            stroke="#9ca3af"
            strokeWidth={1.5}
            strokeDasharray="4 2"
            dot={false}
            name="benchmark"
          />
          <Brush
            dataKey="date"
            height={20}
            stroke="#e5e7eb"
            fill="#f9fafb"
            travellerWidth={6}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

// ── Main component ─────────────────────────────────────────────────────────

export default function BacktestClient({ initialTicker }: { initialTicker: string }) {
  const [ticker, setTicker] = useState(initialTicker.toUpperCase());
  const [lookbackMonths, setLookbackMonths] = useState(12);
  const [holdingDays, setHoldingDays] = useState(20);
  const [entryThreshold, setEntryThreshold] = useState(0.0);

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [gridOpen, setGridOpen] = useState(false);
  const [comparisonRows, setComparisonRows] = useState<CompactResult[]>([]);

  useEffect(() => {
    setComparisonRows(loadComparisons());
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const t = ticker.trim().toUpperCase();
    if (!t) return;

    setLoading(true);
    setResult(null);
    setError(null);

    try {
      const res = await fetch("/api/backtest", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ticker: t,
          lookback_months: lookbackMonths,
          holding_days: holdingDays,
          entry_threshold: entryThreshold,
        }),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error((body as { detail?: string }).detail ?? `HTTP ${res.status}`);
      }

      const data: BacktestResult = await res.json();
      setResult(data);
      const compact: CompactResult = {
        ticker: data.ticker,
        total_return: data.total_return,
        sharpe_ratio: data.sharpe_ratio,
        max_drawdown: data.max_drawdown,
        win_rate: data.win_rate,
        outperformance: data.outperformance,
        run_at: new Date().toISOString().slice(0, 10),
      };
      setComparisonRows(saveComparison(compact));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  const metrics: MetricCardProps[] = result
    ? [
        {
          label: "Total Return",
          value: fmtPct(result.total_return),
          positive: result.total_return > 0 ? true : result.total_return < 0 ? false : null,
          sub: `Ann. ${fmtPct(result.annualized_return)}`,
        },
        {
          label: "Sharpe Ratio",
          value: fmtNum(result.sharpe_ratio),
          positive: result.sharpe_ratio >= 1 ? true : result.sharpe_ratio < 0 ? false : null,
          sub: `Sortino ${fmtNum(result.sortino_ratio)}`,
        },
        {
          label: "Max Drawdown",
          value: fmtPct(result.max_drawdown),
          positive: false,
          sub: "Peak-to-trough",
        },
        {
          label: "Win Rate",
          value: `${(result.win_rate * 100).toFixed(1)}%`,
          positive: result.win_rate >= 0.5 ? true : null,
          sub: `Avg trade ${fmtPct(result.avg_trade_return)}`,
        },
        {
          label: "Sortino Ratio",
          value: fmtNum(result.sortino_ratio),
          positive: result.sortino_ratio >= 1 ? true : result.sortino_ratio < 0 ? false : null,
        },
        {
          label: "Profit Factor",
          value: fmtProfitFactor(result.profit_factor, result.win_rate),
          positive: (result.profit_factor >= 999 || (result.profit_factor === 0 && result.win_rate === 1.0))
            ? true
            : result.profit_factor > 1 ? true : result.profit_factor < 1 ? false : null,
          sub: "Gross profit / gross loss",
        },
        {
          label: "# Trades",
          value: String(result.num_trades),
          positive: null,
          sub: `${result.start_date} – ${result.end_date}`,
        },
        {
          label: "Outperformance",
          value: fmtPct(result.outperformance),
          positive: result.outperformance > 0 ? true : result.outperformance < 0 ? false : null,
          sub: `vs B&H ${fmtPct(result.benchmark_return)}`,
        },
      ]
    : [];

  return (
    <div className="min-h-screen bg-white">
      {/* Header */}
      <header className="border-b border-gray-200 px-6 py-4">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <div>
            <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">AI Quant</p>
            <h1 className="text-lg font-bold leading-tight">Backtest Terminal</h1>
          </div>
          <nav className="flex gap-4 text-sm">
            <a href="/" className="text-gray-500 hover:text-gray-900 transition-colors">
              Research
            </a>
            <a href="/history" className="text-gray-500 hover:text-gray-900 transition-colors">
              History
            </a>
            <span className="text-gray-900 font-medium border-b border-gray-900 pb-0.5">
              Backtest
            </span>
          </nav>
        </div>
      </header>

      <main className="max-w-4xl mx-auto px-6 py-8">
        {/* Parameters form */}
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="border border-gray-200 rounded-lg p-6 space-y-6">
            <h2 className="text-xs uppercase tracking-widest text-gray-400 font-medium">
              Strategy Parameters
            </h2>

            {/* Ticker input */}
            <div className="space-y-1.5">
              <label className="text-sm font-medium text-gray-700" htmlFor="ticker-input">
                Ticker
              </label>
              <input
                id="ticker-input"
                type="text"
                value={ticker}
                onChange={(e) => setTicker(e.target.value.toUpperCase())}
                placeholder="e.g. AAPL"
                maxLength={6}
                required
                pattern="[A-Z]{1,6}"
                className="w-full border border-gray-300 rounded px-3 py-2 text-sm font-mono
                           focus:outline-none focus:ring-1 focus:ring-gray-800 focus:border-gray-800
                           placeholder:text-gray-400"
              />
            </div>

            {/* Sliders */}
            <Slider
              label="Lookback Period"
              value={lookbackMonths}
              min={1}
              max={24}
              step={1}
              display={(v) => `${v} mo`}
              onChange={setLookbackMonths}
            />
            <Slider
              label="Holding Period"
              value={holdingDays}
              min={5}
              max={60}
              step={1}
              display={(v) => `${v} d`}
              onChange={setHoldingDays}
            />
            <Slider
              label="Entry Threshold"
              value={entryThreshold}
              min={-0.20}
              max={0.20}
              step={0.01}
              display={(v) => {
                const pct = Math.round(v * 100);
                return pct > 0 ? `+${pct}%` : `${pct}%`;
              }}
              onChange={setEntryThreshold}
            />

            <div className="flex gap-3">
              <button
                type="submit"
                disabled={loading || !ticker.trim()}
                className="flex-1 px-4 py-2.5 bg-gray-900 text-white text-sm font-medium rounded
                           hover:bg-gray-700 disabled:opacity-40 transition-colors"
              >
                {loading ? "Running backtest…" : "Run Backtest"}
              </button>
              <button
                type="button"
                disabled={loading || !ticker.trim()}
                onClick={() => setGridOpen(true)}
                className="px-4 py-2.5 border border-gray-300 text-gray-700 text-sm font-medium rounded
                           hover:border-gray-500 hover:text-gray-900 disabled:opacity-40 transition-colors"
              >
                Grid Search
              </button>
            </div>
          </div>
        </form>

        {/* Loading */}
        {loading && (
          <div className="text-center py-12 text-gray-500 mt-6">
            <div className="inline-block w-5 h-5 border-2 border-gray-300 border-t-gray-800 rounded-full animate-spin mb-4" />
            <p className="text-sm">Running momentum strategy…</p>
          </div>
        )}

        {/* Error */}
        {error && !loading && (
          <div className="border border-red-200 bg-red-50 rounded-lg px-5 py-4 mt-6">
            <p className="text-sm font-semibold text-red-700 mb-1">Backtest failed</p>
            <p className="text-sm text-red-600">{error}</p>
          </div>
        )}

        {/* Comparison table */}
        {comparisonRows.length > 0 && !loading && (
          <div className="mt-6">
            <ComparisonTable rows={comparisonRows} />
          </div>
        )}

        {/* Results */}
        {result && !loading && (
          <div className="mt-6 space-y-6">
            {/* Result header */}
            <div className="flex items-baseline justify-between">
              <div>
                <h2 className="text-xl font-bold">{result.ticker}</h2>
                <p className="text-sm text-gray-500 mt-0.5">
                  Momentum strategy · {result.start_date} – {result.end_date}
                </p>
              </div>
              <p className="text-xs text-gray-400 font-mono">ID #{result.id}</p>
            </div>

            {/* Warning */}
            {result.warning && (
              <div className="border border-amber-200 bg-amber-50 rounded-lg px-4 py-3">
                <p className="text-sm text-amber-700">{result.warning}</p>
              </div>
            )}

            {/* 8 Metrics cards */}
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              {metrics.map((m) => (
                <MetricCard key={m.label} {...m} />
              ))}
            </div>

            {/* Equity curve chart */}
            {result.equity_curve.length > 0 && (
              <EquityChart curve={result.equity_curve} />
            )}
          </div>
        )}
      </main>

      {gridOpen && (
        <GridSearchModal
          ticker={ticker || "AAPL"}
          entryThreshold={entryThreshold}
          onClose={() => setGridOpen(false)}
          onApply={(lm, hd) => {
            setLookbackMonths(lm);
            setHoldingDays(hd);
          }}
        />
      )}
    </div>
  );
}
