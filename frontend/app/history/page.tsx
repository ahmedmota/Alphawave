"use client";

import { useCallback, useEffect, useState } from "react";

// ── Types ──────────────────────────────────────────────────────────────────

interface ReportSummary {
  id: number;
  ticker: string;
  coverage_score: number;
  gap_count: number;
  directional_view: string | null;
  conviction: number | null;
  created_at: string;
}

interface ReportsResponse {
  reports: ReportSummary[];
  total: number;
  page: number;
  page_size: number;
}

// ── Helpers ─────────────────────────────────────────────────────────────────

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function DirectionBadge({ direction, conviction }: { direction: string | null; conviction: number | null }) {
  if (!direction) return <span style={{ color: "#888" }}>—</span>;
  const colours: Record<string, string> = {
    BULLISH: "#16a34a",
    BEARISH: "#dc2626",
    NEUTRAL: "#ca8a04",
  };
  const bg: Record<string, string> = {
    BULLISH: "#dcfce7",
    BEARISH: "#fee2e2",
    NEUTRAL: "#fef9c3",
  };
  const colour = colours[direction] ?? "#555";
  const bgColour = bg[direction] ?? "#f3f4f6";
  return (
    <span
      style={{
        background: bgColour,
        color: colour,
        padding: "2px 8px",
        borderRadius: 4,
        fontWeight: 600,
        fontSize: 12,
      }}
    >
      {direction}
      {conviction != null && ` ${(conviction * 100).toFixed(0)}%`}
    </span>
  );
}

function CoverageBar({ score }: { score: number }) {
  const pct = Math.round(score * 100);
  const colour = pct >= 80 ? "#16a34a" : pct >= 50 ? "#ca8a04" : "#dc2626";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
      <div
        style={{
          width: 60,
          height: 6,
          background: "#e5e7eb",
          borderRadius: 3,
          overflow: "hidden",
        }}
      >
        <div
          style={{ width: `${pct}%`, height: "100%", background: colour, borderRadius: 3 }}
        />
      </div>
      <span style={{ fontSize: 12, color: "#6b7280" }}>{pct}%</span>
    </div>
  );
}

// ── Main page ────────────────────────────────────────────────────────────────

export default function HistoryPage() {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [tickerFilter, setTickerFilter] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const PAGE_SIZE = 20;

  const load = useCallback(async (p: number, ticker: string) => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ page: String(p), page_size: String(PAGE_SIZE) });
      if (ticker.trim()) params.set("ticker", ticker.trim().toUpperCase());
      const res = await fetch(`/api/reports?${params}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: ReportsResponse = await res.json();
      setReports(data.reports);
      setTotal(data.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load reports");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(page, tickerFilter);
  }, [load, page, tickerFilter]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  function handleTickerChange(e: React.ChangeEvent<HTMLInputElement>) {
    setTickerFilter(e.target.value);
    setPage(1);
  }

  return (
    <div style={{ maxWidth: 960, margin: "0 auto", padding: "32px 16px", fontFamily: "system-ui, sans-serif" }}>
      {/* Header */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 24, fontWeight: 700 }}>Research History</h1>
          <p style={{ margin: "4px 0 0", color: "#6b7280", fontSize: 14 }}>
            {total} report{total !== 1 ? "s" : ""} stored
          </p>
        </div>
        <a
          href="/"
          style={{
            fontSize: 14,
            color: "#3b82f6",
            textDecoration: "none",
            padding: "6px 14px",
            border: "1px solid #93c5fd",
            borderRadius: 6,
          }}
        >
          ← New research
        </a>
      </div>

      {/* Filter */}
      <div style={{ marginBottom: 16 }}>
        <input
          type="text"
          placeholder="Filter by ticker (e.g. AAPL)"
          value={tickerFilter}
          onChange={handleTickerChange}
          style={{
            padding: "8px 12px",
            border: "1px solid #d1d5db",
            borderRadius: 6,
            fontSize: 14,
            width: 220,
            outline: "none",
          }}
        />
      </div>

      {/* Table */}
      {error && (
        <div style={{ background: "#fee2e2", color: "#991b1b", padding: "10px 14px", borderRadius: 6, marginBottom: 16, fontSize: 14 }}>
          {error}
        </div>
      )}

      {loading ? (
        <div style={{ color: "#9ca3af", padding: "40px 0", textAlign: "center" }}>Loading…</div>
      ) : reports.length === 0 ? (
        <div style={{ color: "#9ca3af", padding: "40px 0", textAlign: "center" }}>
          {tickerFilter ? `No reports found for "${tickerFilter.toUpperCase()}"` : "No reports yet. Run a research query to get started."}
        </div>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
            <thead>
              <tr style={{ borderBottom: "2px solid #e5e7eb" }}>
                {["Ticker", "Date", "Gaps", "Coverage", "View", ""].map((h) => (
                  <th
                    key={h}
                    style={{
                      textAlign: "left",
                      padding: "8px 12px",
                      color: "#6b7280",
                      fontWeight: 600,
                      fontSize: 12,
                      textTransform: "uppercase",
                      letterSpacing: "0.05em",
                    }}
                  >
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {reports.map((r, i) => (
                <tr
                  key={r.id}
                  style={{
                    borderBottom: "1px solid #f3f4f6",
                    background: i % 2 === 0 ? "#fff" : "#f9fafb",
                  }}
                >
                  <td style={{ padding: "10px 12px", fontWeight: 700 }}>{r.ticker}</td>
                  <td style={{ padding: "10px 12px", color: "#6b7280" }}>{formatDate(r.created_at)}</td>
                  <td style={{ padding: "10px 12px" }}>
                    <span
                      style={{
                        background: "#eff6ff",
                        color: "#1d4ed8",
                        padding: "2px 8px",
                        borderRadius: 4,
                        fontWeight: 600,
                        fontSize: 12,
                      }}
                    >
                      {r.gap_count}
                    </span>
                  </td>
                  <td style={{ padding: "10px 12px" }}>
                    <CoverageBar score={r.coverage_score} />
                  </td>
                  <td style={{ padding: "10px 12px" }}>
                    <DirectionBadge direction={r.directional_view} conviction={r.conviction} />
                  </td>
                  <td style={{ padding: "10px 12px" }}>
                    <a
                      href={`/history/${r.id}`}
                      style={{ color: "#3b82f6", textDecoration: "none", fontSize: 13 }}
                    >
                      View →
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div style={{ display: "flex", gap: 8, marginTop: 20, alignItems: "center" }}>
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page === 1}
            style={{
              padding: "6px 14px",
              border: "1px solid #d1d5db",
              borderRadius: 6,
              background: page === 1 ? "#f9fafb" : "#fff",
              color: page === 1 ? "#9ca3af" : "#374151",
              cursor: page === 1 ? "default" : "pointer",
              fontSize: 14,
            }}
          >
            ←
          </button>
          <span style={{ fontSize: 14, color: "#6b7280" }}>
            Page {page} of {totalPages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            disabled={page === totalPages}
            style={{
              padding: "6px 14px",
              border: "1px solid #d1d5db",
              borderRadius: 6,
              background: page === totalPages ? "#f9fafb" : "#fff",
              color: page === totalPages ? "#9ca3af" : "#374151",
              cursor: page === totalPages ? "default" : "pointer",
              fontSize: 14,
            }}
          >
            →
          </button>
        </div>
      )}
    </div>
  );
}
