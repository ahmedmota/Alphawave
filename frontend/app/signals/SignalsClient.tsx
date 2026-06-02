'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'

interface DashboardData {
  days: number
  total_signals: number
  graded_signals: number
  overall_accuracy: number | null
  per_ticker: Array<{
    ticker: string
    graded_count: number
    accuracy: number | null
  }>
}

function AccuracyBadge({ accuracy }: { accuracy: number | null }) {
  if (accuracy === null) {
    return <span style={{ color: '#9ca3af', fontSize: '14px' }}>No graded signals yet</span>
  }
  const pct = Math.round(accuracy * 100)
  const color = pct >= 60 ? '#16a34a' : pct >= 50 ? '#d97706' : '#dc2626'
  return (
    <span style={{ color, fontWeight: 700, fontSize: '16px' }}>{pct}%</span>
  )
}

export default function SignalsClient() {
  const [dashboard, setDashboard] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [days, setDays] = useState(90)

  useEffect(() => {
    setLoading(true)
    setError(null)
    fetch(`/api/accuracy/dashboard?days=${days}`)
      .then(r => r.json())
      .then((data: DashboardData) => setDashboard(data))
      .catch(() => setError('Failed to load accuracy data'))
      .finally(() => setLoading(false))
  }, [days])

  return (
    <div style={{ minHeight: '100vh', background: '#f9fafb', padding: '32px' }}>
      <div style={{ maxWidth: '900px', margin: '0 auto' }}>

        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '24px' }}>
          <div>
            <h1 style={{ fontSize: '24px', fontWeight: 700, color: '#111827', margin: 0 }}>
              Signal Accuracy
            </h1>
            <p style={{ color: '#6b7280', fontSize: '14px', marginTop: '4px' }}>
              Directional accuracy of AI-generated signals vs. realized returns
            </p>
          </div>
          <Link href="/" style={{ color: '#6b7280', fontSize: '14px', textDecoration: 'none' }}>
            ← Back
          </Link>
        </div>

        {/* Window selector */}
        <div style={{ marginBottom: '24px', display: 'flex', gap: '8px' }}>
          {[30, 60, 90, 180].map(d => (
            <button
              key={d}
              onClick={() => setDays(d)}
              style={{
                padding: '6px 14px',
                borderRadius: '6px',
                border: '1px solid',
                borderColor: days === d ? '#2563eb' : '#e5e7eb',
                background: days === d ? '#2563eb' : '#fff',
                color: days === d ? '#fff' : '#374151',
                fontSize: '13px',
                cursor: 'pointer',
                fontWeight: days === d ? 600 : 400,
              }}
            >
              {d}d
            </button>
          ))}
        </div>

        {loading && (
          <p style={{ color: '#9ca3af', fontSize: '14px' }}>Loading…</p>
        )}

        {error && (
          <p style={{ color: '#dc2626', fontSize: '14px' }}>{error}</p>
        )}

        {!loading && !error && dashboard && (
          <>
            {/* Summary cards */}
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '16px', marginBottom: '24px' }}>
              {[
                { label: 'Total Signals', value: dashboard.total_signals.toString() },
                { label: 'Graded Signals', value: dashboard.graded_signals.toString() },
                {
                  label: 'Overall Accuracy',
                  value: dashboard.overall_accuracy !== null
                    ? `${Math.round(dashboard.overall_accuracy * 100)}%`
                    : '—',
                },
              ].map(card => (
                <div
                  key={card.label}
                  style={{
                    background: '#fff',
                    border: '1px solid #e5e7eb',
                    borderRadius: '8px',
                    padding: '20px',
                  }}
                >
                  <p style={{ fontSize: '12px', color: '#6b7280', textTransform: 'uppercase', letterSpacing: '0.05em', margin: 0 }}>
                    {card.label}
                  </p>
                  <p style={{ fontSize: '28px', fontWeight: 700, color: '#111827', margin: '8px 0 0' }}>
                    {card.value}
                  </p>
                </div>
              ))}
            </div>

            {/* No graded signals placeholder */}
            {dashboard.graded_signals === 0 && (
              <div style={{
                background: '#fff',
                border: '1px solid #e5e7eb',
                borderRadius: '8px',
                padding: '40px',
                textAlign: 'center',
              }}>
                <p style={{ fontSize: '16px', color: '#6b7280', margin: 0 }}>
                  No graded signals yet
                </p>
                <p style={{ fontSize: '13px', color: '#9ca3af', marginTop: '8px' }}>
                  Signals are graded ~30 days after emission. Check back after the first signals have played out.
                </p>
              </div>
            )}

            {/* Per-ticker table */}
            {dashboard.per_ticker.length > 0 && (
              <div style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', overflow: 'hidden' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr style={{ background: '#f9fafb' }}>
                      {['Ticker', 'Graded Signals', 'Directional Accuracy'].map(h => (
                        <th
                          key={h}
                          style={{
                            padding: '10px 16px',
                            textAlign: 'left',
                            fontSize: '12px',
                            color: '#6b7280',
                            textTransform: 'uppercase',
                            letterSpacing: '0.05em',
                            borderBottom: '1px solid #e5e7eb',
                          }}
                        >
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {dashboard.per_ticker.map(row => (
                      <tr key={row.ticker} style={{ borderBottom: '1px solid #f3f4f6' }}>
                        <td style={{ padding: '12px 16px', fontWeight: 600, color: '#111827' }}>
                          {row.ticker}
                        </td>
                        <td style={{ padding: '12px 16px', color: '#374151' }}>
                          {row.graded_count}
                        </td>
                        <td style={{ padding: '12px 16px' }}>
                          <AccuracyBadge accuracy={row.accuracy} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
