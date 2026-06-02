'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import Link from 'next/link'

// ── Types ─────────────────────────────────────────────────────────────────────

interface WatchlistEntry {
  id: number
  ticker: string
  notes: string | null
  added_at: string | null
  last_research_at: string | null
}

interface SignalSummary {
  direction: string
  conviction: number
}

interface EnrichedEntry extends WatchlistEntry {
  signal: SignalSummary | null
  signalLoading: boolean
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function daysSince(iso: string | null): string {
  if (!iso) return '—'
  const ms = Date.now() - new Date(iso).getTime()
  const days = Math.floor(ms / 86_400_000)
  if (days === 0) return 'Today'
  if (days === 1) return '1 day ago'
  return `${days} days ago`
}

function directionBadge(direction: string | null | undefined): React.ReactElement {
  if (!direction) return <span className="badge-neutral">No signal yet</span>
  const isUp = direction.includes('BUY')
  const isDown = direction.includes('SELL')
  const label = direction.replace('_', ' ')
  if (isUp) return <span className="badge-green">{label}</span>
  if (isDown) return <span className="badge-red">{label}</span>
  return <span className="badge-neutral">{label}</span>
}

async function fetchSignal(ticker: string): Promise<SignalSummary | null> {
  try {
    const res = await fetch(`/api/signal/latest?ticker=${ticker}`)
    if (!res.ok) return null
    const data = await res.json() as { direction: string; conviction: number } | null
    if (!data) return null
    return { direction: data.direction, conviction: data.conviction }
  } catch {
    return null
  }
}

// ── Component ─────────────────────────────────────────────────────────────────

export default function WatchlistClient() {
  const [entries, setEntries] = useState<EnrichedEntry[]>([])
  const [loading, setLoading] = useState(true)
  const [input, setInput] = useState('')
  const [addError, setAddError] = useState<string | null>(null)
  const [researchingTickers, setResearchingTickers] = useState<Set<string>>(new Set())
  const inputRef = useRef<HTMLInputElement>(null)

  const enrichEntry = useCallback(
    async (entry: WatchlistEntry): Promise<EnrichedEntry> => {
      const signal = await fetchSignal(entry.ticker)
      return { ...entry, signal, signalLoading: false }
    },
    [],
  )

  const loadWatchlist = useCallback(async () => {
    setLoading(true)
    try {
      const res = await fetch('/api/watchlist')
      if (!res.ok) return
      const raw = await res.json() as WatchlistEntry[]
      // Set rows immediately without signals, then enrich in parallel
      const skeleton: EnrichedEntry[] = raw.map((e) => ({
        ...e, signal: null, signalLoading: true,
      }))
      setEntries(skeleton)
      const enriched = await Promise.all(raw.map(enrichEntry))
      setEntries(enriched)
    } finally {
      setLoading(false)
    }
  }, [enrichEntry])

  useEffect(() => {
    void loadWatchlist()
  }, [loadWatchlist])

  const addTicker = useCallback(async () => {
    const ticker = input.trim().toUpperCase()
    if (!ticker || !/^[A-Z]{1,6}$/.test(ticker)) {
      setAddError('Enter a valid ticker (1–6 letters)')
      return
    }
    setAddError(null)
    try {
      const res = await fetch('/api/watchlist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ticker }),
      })
      if (!res.ok) {
        const err = await res.json() as { detail?: string }
        setAddError(err.detail ?? 'Failed to add ticker')
        return
      }
      setInput('')
      await loadWatchlist()
    } catch {
      setAddError('Network error')
    }
  }, [input, loadWatchlist])

  const removeTicker = useCallback(async (ticker: string) => {
    try {
      await fetch(`/api/watchlist/${ticker}`, { method: 'DELETE' })
      setEntries((prev) => prev.filter((e) => e.ticker !== ticker))
    } catch {
      // silent — row stays; user can retry
    }
  }, [])

  const runResearch = useCallback(async (ticker: string) => {
    setResearchingTickers((prev) => new Set(prev).add(ticker))
    try {
      await fetch(`/api/watchlist/${ticker}`, { method: 'POST' })
    } finally {
      // Poll for updated signal after a short delay
      setTimeout(async () => {
        const signal = await fetchSignal(ticker)
        setEntries((prev) =>
          prev.map((e) => e.ticker === ticker ? { ...e, signal, signalLoading: false } : e),
        )
        setResearchingTickers((prev) => {
          const next = new Set(prev)
          next.delete(ticker)
          return next
        })
      }, 5_000)
    }
  }, [])

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLInputElement>) => {
      if (e.key === 'Enter') void addTicker()
    },
    [addTicker],
  )

  return (
    <div style={{ minHeight: '100vh', background: '#0f172a', color: '#e2e8f0', fontFamily: 'monospace' }}>
      <style>{`
        .badge-green  { background:#16a34a; color:#fff; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
        .badge-red    { background:#dc2626; color:#fff; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
        .badge-neutral{ background:#475569; color:#e2e8f0; padding:2px 8px; border-radius:4px; font-size:11px; font-weight:600; }
        .btn-ghost    { background:transparent; border:1px solid #334155; color:#94a3b8; padding:4px 10px; border-radius:4px; cursor:pointer; font-size:12px; }
        .btn-ghost:hover { background:#1e293b; color:#e2e8f0; }
        .btn-danger   { background:transparent; border:1px solid #7f1d1d; color:#f87171; padding:4px 10px; border-radius:4px; cursor:pointer; font-size:12px; }
        .btn-danger:hover { background:#450a0a; }
        .btn-primary  { background:#2563eb; border:none; color:#fff; padding:6px 16px; border-radius:4px; cursor:pointer; font-size:13px; }
        .btn-primary:hover { background:#1d4ed8; }
        .input-field  { background:#1e293b; border:1px solid #334155; color:#e2e8f0; padding:6px 12px; border-radius:4px; font-size:13px; width:180px; outline:none; }
        .input-field:focus { border-color:#2563eb; }
        table { border-collapse:collapse; width:100%; }
        th,td { text-align:left; padding:10px 14px; border-bottom:1px solid #1e293b; font-size:13px; }
        th { color:#64748b; font-size:11px; text-transform:uppercase; letter-spacing:.05em; }
        tr:hover td { background:#0f1a2b; }
        .spinning { animation: spin 1s linear infinite; display:inline-block; }
        @keyframes spin { from{transform:rotate(0deg)} to{transform:rotate(360deg)} }
      `}</style>

      {/* Nav */}
      <nav style={{ borderBottom:'1px solid #1e293b', padding:'12px 24px', display:'flex', gap:24, alignItems:'center' }}>
        <Link href="/" style={{ color:'#94a3b8', textDecoration:'none', fontSize:13 }}>← Terminal</Link>
        <Link href="/backtest" style={{ color:'#94a3b8', textDecoration:'none', fontSize:13 }}>Backtest</Link>
        <span style={{ color:'#2563eb', fontSize:13, fontWeight:600 }}>Watchlist</span>
      </nav>

      <main style={{ maxWidth:900, margin:'0 auto', padding:'32px 24px' }}>
        {/* Header */}
        <div style={{ display:'flex', justifyContent:'space-between', alignItems:'center', marginBottom:24 }}>
          <h1 style={{ margin:0, fontSize:22, fontWeight:700, color:'#f1f5f9' }}>Watchlist</h1>
          <div style={{ display:'flex', gap:8, alignItems:'center' }}>
            <input
              ref={inputRef}
              className="input-field"
              value={input}
              onChange={(e) => setInput(e.target.value.toUpperCase())}
              onKeyDown={handleKeyDown}
              placeholder="Ticker (e.g. AAPL)"
              maxLength={6}
            />
            <button className="btn-primary" onClick={() => void addTicker()}>Add</button>
          </div>
        </div>

        {addError && (
          <p style={{ color:'#f87171', fontSize:12, marginBottom:12 }}>{addError}</p>
        )}

        {/* Table or empty state */}
        {loading ? (
          <p style={{ color:'#64748b' }}>Loading watchlist…</p>
        ) : entries.length === 0 ? (
          <div style={{ textAlign:'center', padding:'64px 0', color:'#475569' }}>
            <p style={{ fontSize:16, marginBottom:8 }}>Add tickers to start tracking signals.</p>
            <p style={{ fontSize:13 }}>Type a ticker above and press Enter or click Add.</p>
          </div>
        ) : (
          <div style={{ overflowX: 'auto', width: '100%' }}>
          <table style={{ minWidth: 520 }}>
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Signal</th>
                <th>Conviction</th>
                <th>Last Updated</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => {
                const isResearching = researchingTickers.has(entry.ticker)
                return (
                  <tr key={entry.ticker}>
                    <td>
                      <Link
                        href={`/?ticker=${entry.ticker}`}
                        style={{ color:'#60a5fa', textDecoration:'none', fontWeight:600 }}
                      >
                        {entry.ticker}
                      </Link>
                    </td>
                    <td>
                      {entry.signalLoading
                        ? <span style={{ color:'#475569', fontSize:11 }}>…</span>
                        : directionBadge(entry.signal?.direction)}
                    </td>
                    <td style={{ color:'#94a3b8' }}>
                      {entry.signal ? `${(entry.signal.conviction * 100).toFixed(0)}%` : '—'}
                    </td>
                    <td style={{ color:'#64748b' }}>
                      {daysSince(entry.last_research_at)}
                    </td>
                    <td>
                      <div style={{ display:'flex', gap:6 }}>
                        <button
                          className="btn-ghost"
                          disabled={isResearching}
                          onClick={() => void runResearch(entry.ticker)}
                        >
                          {isResearching ? <span className="spinning">↻</span> : '↻'} Re-run
                        </button>
                        <button
                          className="btn-danger"
                          onClick={() => void removeTicker(entry.ticker)}
                        >
                          Remove
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          </div>
        )}
      </main>
    </div>
  )
}
