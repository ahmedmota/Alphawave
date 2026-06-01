"use client";

import { useState } from "react";

interface GridBacktestResult {
  params: Record<string, number>;
  sharpe_ratio: number;
  num_trades: number;
}

interface GridSearchResult {
  ticker: string;
  results: GridBacktestResult[];
  best_sharpe_params: Record<string, number>;
}

interface GridSearchModalProps {
  ticker: string;
  entryThreshold: number;
  onClose: () => void;
  onApply: (lookbackMonths: number, holdingDays: number) => void;
}

const LOOKBACK_OPTIONS = [3, 6, 9, 12, 18, 24];
const HOLDING_OPTIONS = [5, 10, 20, 30, 45, 60];

function sharpeColor(sharpe: number): string {
  const clamped = Math.max(-0.5, Math.min(2.0, sharpe));
  const t = (clamped + 0.5) / 2.5;
  if (t < 0.5) {
    const g = Math.round(200 * (t * 2));
    return `rgb(240, ${g}, 60)`;
  }
  const r = Math.round(220 * (1 - (t - 0.5) * 2));
  return `rgb(${r}, 185, 60)`;
}

export default function GridSearchModal({
  ticker,
  entryThreshold,
  onClose,
  onApply,
}: GridSearchModalProps) {
  const [selectedLookbacks, setSelectedLookbacks] = useState<number[]>([3, 6, 12]);
  const [selectedHoldings, setSelectedHoldings] = useState<number[]>([10, 20, 30]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<GridSearchResult | null>(null);

  function toggleLookback(v: number) {
    setSelectedLookbacks((prev) =>
      prev.includes(v)
        ? prev.filter((x) => x !== v)
        : [...prev, v].sort((a, b) => a - b)
    );
  }

  function toggleHolding(v: number) {
    setSelectedHoldings((prev) =>
      prev.includes(v)
        ? prev.filter((x) => x !== v)
        : [...prev, v].sort((a, b) => a - b)
    );
  }

  const combos = selectedLookbacks.length * selectedHoldings.length;

  async function handleRun() {
    if (selectedLookbacks.length < 2 || selectedHoldings.length < 2) {
      setError("Select at least 2 values for each parameter.");
      return;
    }
    if (combos > 16) {
      setError("Maximum 16 combinations (4×4). Reduce your selections.");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const res = await fetch("/api/backtest/grid", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ticker,
          lookback_months: selectedLookbacks,
          holding_days: selectedHoldings,
          entry_threshold: entryThreshold,
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(
          (body as { detail?: string }).detail ?? `HTTP ${res.status}`
        );
      }
      setResult(await res.json() as GridSearchResult);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }

  const heatmap: Record<string, number> = {};
  if (result) {
    for (const r of result.results) {
      heatmap[`${r.params.lookback_months}_${r.params.holding_days}`] = r.sharpe_ratio;
    }
  }

  const lookbackRows = result
    ? [...new Set(result.results.map((r) => r.params.lookback_months))].sort(
        (a, b) => a - b
      )
    : selectedLookbacks;

  const holdingCols = result
    ? [...new Set(result.results.map((r) => r.params.holding_days))].sort(
        (a, b) => a - b
      )
    : selectedHoldings;

  return (
    <div
      className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-gray-100 px-6 py-4">
          <div>
            <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
              Grid Search
            </p>
            <h3 className="text-base font-bold">{ticker} — Parameter Scan</h3>
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="text-gray-400 hover:text-gray-700 transition-colors text-2xl leading-none w-8 h-8 flex items-center justify-center"
          >
            ×
          </button>
        </div>

        <div className="px-6 py-5 space-y-5">
          {/* Lookback toggles */}
          <div className="space-y-2">
            <p className="text-sm font-medium text-gray-700">Lookback Months</p>
            <div className="flex flex-wrap gap-2">
              {LOOKBACK_OPTIONS.map((v) => (
                <button
                  key={v}
                  onClick={() => toggleLookback(v)}
                  className={`px-3 py-1 rounded text-sm border transition-colors ${
                    selectedLookbacks.includes(v)
                      ? "bg-gray-900 text-white border-gray-900"
                      : "bg-white text-gray-600 border-gray-300 hover:border-gray-500"
                  }`}
                >
                  {v}mo
                </button>
              ))}
            </div>
          </div>

          {/* Holding toggles */}
          <div className="space-y-2">
            <p className="text-sm font-medium text-gray-700">Holding Days</p>
            <div className="flex flex-wrap gap-2">
              {HOLDING_OPTIONS.map((v) => (
                <button
                  key={v}
                  onClick={() => toggleHolding(v)}
                  className={`px-3 py-1 rounded text-sm border transition-colors ${
                    selectedHoldings.includes(v)
                      ? "bg-gray-900 text-white border-gray-900"
                      : "bg-white text-gray-600 border-gray-300 hover:border-gray-500"
                  }`}
                >
                  {v}d
                </button>
              ))}
            </div>
          </div>

          <p className="text-xs text-gray-400">
            {combos} combination{combos !== 1 ? "s" : ""} selected
            {combos > 16 && (
              <span className="text-red-500 ml-1">— max 16</span>
            )}
          </p>

          {error && (
            <p className="text-sm text-red-600 bg-red-50 border border-red-200 rounded px-3 py-2">
              {error}
            </p>
          )}

          <button
            onClick={handleRun}
            disabled={
              loading ||
              selectedLookbacks.length < 2 ||
              selectedHoldings.length < 2 ||
              combos > 16
            }
            className="w-full px-4 py-2.5 bg-gray-900 text-white text-sm font-medium rounded
                       hover:bg-gray-700 disabled:opacity-40 transition-colors"
          >
            {loading ? "Scanning…" : `Run ${combos} Combinations`}
          </button>

          {/* Heatmap */}
          {result && (
            <div className="space-y-3">
              <div>
                <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
                  Sharpe Ratio Heatmap
                </p>
                <p className="text-xs text-gray-400 mt-0.5">
                  Click a cell to apply those parameters
                </p>
              </div>

              <div className="overflow-x-auto">
                <table className="text-xs border-collapse w-full">
                  <thead>
                    <tr>
                      <th className="text-left text-gray-400 font-normal py-1 pr-3 w-16">
                        look ↓ / hold →
                      </th>
                      {holdingCols.map((h) => (
                        <th
                          key={h}
                          className="text-gray-500 font-medium py-1 px-1 text-center"
                        >
                          {h}d
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {lookbackRows.map((lm) => (
                      <tr key={lm}>
                        <td className="text-gray-500 font-medium py-1 pr-3">
                          {lm}mo
                        </td>
                        {holdingCols.map((hd) => {
                          const sharpe =
                            heatmap[`${lm}_${hd}`] ?? 0;
                          const isBest =
                            result.best_sharpe_params.lookback_months === lm &&
                            result.best_sharpe_params.holding_days === hd;
                          return (
                            <td
                              key={hd}
                              onClick={() => {
                                onApply(lm, hd);
                                onClose();
                              }}
                              title={`Lookback ${lm}mo · Holding ${hd}d · Sharpe ${sharpe.toFixed(2)}`}
                              style={{
                                backgroundColor: sharpeColor(sharpe),
                              }}
                              className={`py-1.5 px-2 text-center cursor-pointer rounded
                                         font-mono tabular-nums text-gray-900 text-[11px]
                                         hover:opacity-75 transition-opacity
                                         ${isBest ? "ring-2 ring-offset-1 ring-gray-900" : ""}`}
                            >
                              {sharpe.toFixed(2)}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {result.best_sharpe_params.lookback_months !== undefined && (
                <p className="text-xs text-gray-500">
                  Best:{" "}
                  <span className="font-semibold text-gray-900">
                    {result.best_sharpe_params.lookback_months}mo lookback ·{" "}
                    {result.best_sharpe_params.holding_days}d holding
                  </span>
                </p>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
