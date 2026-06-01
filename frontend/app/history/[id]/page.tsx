"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";

interface Gap {
  category: string;
  severity: string;
  description?: string;
  excerpt?: string;
  source_ref: string;
  what_to_check?: string;
}

interface RedFlag {
  flag: string;
  source_ref: string;
  severity: string;
}

interface DirectionalView {
  direction: string;
  conviction: number;
  rationale: string;
}

interface ReportDetail {
  id: number;
  ticker: string;
  coverage_score: number;
  gap_count: number;
  directional_view: string | null;
  conviction: number | null;
  created_at: string;
  gaps_detected: Gap[];
  red_flags: RedFlag[];
  what_to_investigate_next: string[];
}

function severityColour(sev: string) {
  if (sev === "HIGH") return { bg: "#fee2e2", text: "#991b1b" };
  if (sev === "MEDIUM") return { bg: "#fff7ed", text: "#92400e" };
  return { bg: "#f0fdf4", text: "#166534" };
}

export default function ReportDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [report, setReport] = useState<ReportDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      setLoading(true);
      try {
        const res = await fetch(`/api/v1/reports/${id}`);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        setReport(await res.json());
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load report");
      } finally {
        setLoading(false);
      }
    }
    if (id) load();
  }, [id]);

  if (loading) return <div style={{ padding: 32, color: "#9ca3af" }}>Loading…</div>;
  if (error) return <div style={{ padding: 32, color: "#dc2626" }}>{error}</div>;
  if (!report) return null;

  const dirColour = report.directional_view === "BULLISH" ? "#16a34a"
    : report.directional_view === "BEARISH" ? "#dc2626"
    : "#ca8a04";

  return (
    <div style={{ maxWidth: 800, margin: "0 auto", padding: "32px 16px", fontFamily: "system-ui, sans-serif" }}>
      {/* Nav */}
      <a href="/history" style={{ fontSize: 13, color: "#3b82f6", textDecoration: "none" }}>
        ← Back to history
      </a>

      {/* Header */}
      <div style={{ marginTop: 16, marginBottom: 24 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 12 }}>
          <h1 style={{ margin: 0, fontSize: 28, fontWeight: 800 }}>{report.ticker}</h1>
          {report.directional_view && (
            <span style={{ color: dirColour, fontWeight: 700, fontSize: 16 }}>
              {report.directional_view}
              {report.conviction != null && ` (${(report.conviction * 100).toFixed(0)}%)`}
            </span>
          )}
        </div>
        <p style={{ margin: "4px 0 0", color: "#6b7280", fontSize: 13 }}>
          {new Date(report.created_at).toLocaleString("en-US", {
            month: "long", day: "numeric", year: "numeric",
            hour: "2-digit", minute: "2-digit",
          })}
          {" · "}Coverage: {Math.round(report.coverage_score * 100)}%
          {" · "}{report.gap_count} gaps
        </p>
      </div>

      {/* Gaps */}
      {report.gaps_detected.length > 0 && (
        <section style={{ marginBottom: 32 }}>
          <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 12 }}>
            Gaps Detected ({report.gaps_detected.length})
          </h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {report.gaps_detected.map((g, i) => {
              const { bg, text } = severityColour(g.severity);
              return (
                <div
                  key={i}
                  style={{
                    border: "1px solid #e5e7eb",
                    borderRadius: 8,
                    padding: "14px 16px",
                    background: "#fff",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6 }}>
                    <span style={{ fontSize: 12, color: "#6b7280", textTransform: "uppercase", letterSpacing: "0.04em" }}>
                      {g.category}
                    </span>
                    <span style={{ background: bg, color: text, fontSize: 11, fontWeight: 700, padding: "2px 7px", borderRadius: 4 }}>
                      {g.severity}
                    </span>
                  </div>
                  <p style={{ margin: "0 0 6px", fontSize: 14 }}>{g.description ?? g.excerpt}</p>
                  <p style={{ margin: 0, fontSize: 12, color: "#9ca3af" }}>
                    Source: <span style={{ color: "#374151" }}>{g.source_ref}</span>
                  </p>
                  {g.what_to_check && (
                    <p style={{ margin: "6px 0 0", fontSize: 12, color: "#4b5563" }}>
                      → {g.what_to_check}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Red flags */}
      {report.red_flags.length > 0 && (
        <section style={{ marginBottom: 32 }}>
          <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 12, color: "#dc2626" }}>
            Red Flags ({report.red_flags.length})
          </h2>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {report.red_flags.map((f, i) => (
              <div key={i} style={{ background: "#fee2e2", borderRadius: 8, padding: "12px 14px" }}>
                <p style={{ margin: "0 0 4px", fontSize: 14, fontWeight: 600, color: "#7f1d1d" }}>{f.flag}</p>
                <p style={{ margin: 0, fontSize: 12, color: "#991b1b" }}>Source: {f.source_ref}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Investigate next */}
      {report.what_to_investigate_next.length > 0 && (
        <section>
          <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 12 }}>Investigate Next</h2>
          <ul style={{ margin: 0, paddingLeft: 20 }}>
            {report.what_to_investigate_next.map((q, i) => (
              <li key={i} style={{ fontSize: 14, marginBottom: 6, color: "#374151" }}>{q}</li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
