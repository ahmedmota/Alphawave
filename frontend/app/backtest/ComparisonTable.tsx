"use client";

import { useState } from "react";

export interface CompactResult {
  ticker: string;
  total_return: number;
  sharpe_ratio: number;
  max_drawdown: number;
  win_rate: number;
  outperformance: number;
  run_at: string;
}

const STORAGE_KEY = "backtest_comparisons";
const MAX_ROWS = 5;

export function loadComparisons(): CompactResult[] {
  if (typeof window === "undefined") return [];
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]") as CompactResult[];
  } catch {
    return [];
  }
}

export function saveComparison(r: CompactResult): CompactResult[] {
  const existing = loadComparisons().filter((x) => x.ticker !== r.ticker);
  const updated = [r, ...existing].slice(0, MAX_ROWS);
  localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  return updated;
}

type SortKey = Exclude<keyof CompactResult, "ticker" | "run_at">;

interface ComparisonTableProps {
  rows: CompactResult[];
}

function fmtPct(n: number, d = 1): string {
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(d)}%`;
}

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "total_return", label: "Total Return" },
  { key: "sharpe_ratio", label: "Sharpe" },
  { key: "max_drawdown", label: "Max Drawdown" },
  { key: "win_rate", label: "Win Rate" },
  { key: "outperformance", label: "Outperf." },
];

export default function ComparisonTable({ rows }: ComparisonTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>("sharpe_ratio");
  const [sortDir, setSortDir] = useState<"desc" | "asc">("desc");

  if (rows.length === 0) return null;

  function handleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  }

  const sorted = [...rows].sort((a, b) => {
    const diff = a[sortKey] - b[sortKey];
    return sortDir === "desc" ? -diff : diff;
  });

  return (
    <div className="border border-gray-200 rounded-lg overflow-hidden">
      <div className="px-5 py-3 border-b border-gray-100">
        <p className="text-xs uppercase tracking-widest text-gray-400 font-medium">
          Compare Tickers
        </p>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50">
              <th className="text-left px-5 py-2.5 text-xs uppercase tracking-wide text-gray-500 font-medium">
                Ticker
              </th>
              {COLUMNS.map(({ key, label }) => (
                <th
                  key={key}
                  onClick={() => handleSort(key)}
                  className="text-right px-4 py-2.5 text-xs uppercase tracking-wide
                             text-gray-500 font-medium cursor-pointer select-none
                             hover:text-gray-900 transition-colors"
                >
                  {label}
                  {sortKey === key && (
                    <span className="ml-1 text-gray-400">
                      {sortDir === "desc" ? "↓" : "↑"}
                    </span>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sorted.map((r) => (
              <tr
                key={r.ticker}
                className="border-t border-gray-100 hover:bg-gray-50 transition-colors"
              >
                <td className="px-5 py-3 font-mono font-semibold text-gray-900">
                  {r.ticker}
                </td>
                <td
                  className={`px-4 py-3 text-right tabular-nums ${
                    r.total_return >= 0 ? "text-emerald-700" : "text-red-600"
                  }`}
                >
                  {fmtPct(r.total_return)}
                </td>
                <td
                  className={`px-4 py-3 text-right tabular-nums ${
                    r.sharpe_ratio >= 1
                      ? "text-emerald-700"
                      : r.sharpe_ratio < 0
                      ? "text-red-600"
                      : "text-gray-700"
                  }`}
                >
                  {r.sharpe_ratio.toFixed(2)}
                </td>
                <td className="px-4 py-3 text-right tabular-nums text-red-600">
                  {fmtPct(r.max_drawdown)}
                </td>
                <td
                  className={`px-4 py-3 text-right tabular-nums ${
                    r.win_rate >= 0.5 ? "text-emerald-700" : "text-gray-700"
                  }`}
                >
                  {(r.win_rate * 100).toFixed(1)}%
                </td>
                <td
                  className={`px-4 py-3 text-right tabular-nums ${
                    r.outperformance >= 0 ? "text-emerald-700" : "text-red-600"
                  }`}
                >
                  {fmtPct(r.outperformance)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
