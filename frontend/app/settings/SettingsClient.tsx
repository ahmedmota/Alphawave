'use client'

import { useState, useEffect } from 'react'
import Link from 'next/link'

interface Prefs {
  email_address: string
  email_enabled: boolean
  min_conviction_for_alert: number
  digest_time_local: string
  timezone: string
  webhook_url: string
  webhook_secret: string
  webhook_enabled: boolean
}

const DEFAULT_PREFS: Prefs = {
  email_address: '',
  email_enabled: true,
  min_conviction_for_alert: 0.6,
  digest_time_local: '07:00',
  timezone: 'America/New_York',
  webhook_url: '',
  webhook_secret: '',
  webhook_enabled: false,
}

export default function SettingsClient() {
  const [prefs, setPrefs] = useState<Prefs>(DEFAULT_PREFS)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saveMsg, setSaveMsg] = useState<string | null>(null)
  const [webhookStatus, setWebhookStatus] = useState<string | null>(null)
  const [webhookTesting, setWebhookTesting] = useState(false)

  useEffect(() => {
    fetch('/api/notifications/preferences')
      .then(r => r.ok ? r.json() : null)
      .then((data: Prefs | null) => {
        if (data) setPrefs(data)
      })
      .catch(() => null)
      .finally(() => setLoading(false))
  }, [])

  function update<K extends keyof Prefs>(key: K, value: Prefs[K]) {
    setPrefs(prev => ({ ...prev, [key]: value }))
  }

  async function handleSave() {
    setSaving(true)
    setSaveMsg(null)
    try {
      const res = await fetch('/api/notifications/preferences', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(prefs),
      })
      if (res.ok) {
        setSaveMsg('Preferences saved.')
      } else {
        setSaveMsg('Error saving preferences.')
      }
    } catch {
      setSaveMsg('Network error.')
    } finally {
      setSaving(false)
      setTimeout(() => setSaveMsg(null), 3000)
    }
  }

  async function handleTestWebhook() {
    setWebhookTesting(true)
    setWebhookStatus(null)
    try {
      const res = await fetch('/api/notifications/test-webhook', { method: 'POST' })
      const data = await res.json() as { status_code?: number; error?: string }
      if (res.ok && data.status_code) {
        setWebhookStatus(`Delivered — HTTP ${data.status_code}`)
      } else {
        setWebhookStatus(`Error: ${data.error ?? res.statusText}`)
      }
    } catch {
      setWebhookStatus('Network error sending test webhook')
    } finally {
      setWebhookTesting(false)
    }
  }

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <p style={{ color: '#9ca3af' }}>Loading…</p>
      </div>
    )
  }

  const inputStyle: React.CSSProperties = {
    width: '100%',
    padding: '8px 12px',
    border: '1px solid #e5e7eb',
    borderRadius: '6px',
    fontSize: '14px',
    color: '#111827',
    boxSizing: 'border-box',
  }

  const labelStyle: React.CSSProperties = {
    display: 'block',
    fontSize: '13px',
    fontWeight: 600,
    color: '#374151',
    marginBottom: '6px',
  }

  return (
    <div style={{ minHeight: '100vh', background: '#f9fafb', padding: '32px' }}>
      <div style={{ maxWidth: '640px', margin: '0 auto' }}>

        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '28px' }}>
          <h1 style={{ fontSize: '22px', fontWeight: 700, color: '#111827', margin: 0 }}>Settings</h1>
          <Link href="/" style={{ color: '#6b7280', fontSize: '14px', textDecoration: 'none' }}>
            ← Back
          </Link>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>

          {/* Email digest section */}
          <section style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '24px' }}>
            <h2 style={{ fontSize: '15px', fontWeight: 700, color: '#111827', marginTop: 0, marginBottom: '16px' }}>
              Email Digest
            </h2>

            <div style={{ marginBottom: '14px' }}>
              <label style={labelStyle}>Email address</label>
              <input
                type="email"
                value={prefs.email_address}
                onChange={e => update('email_address', e.target.value)}
                placeholder="you@example.com"
                style={inputStyle}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
              <input
                type="checkbox"
                id="email_enabled"
                checked={prefs.email_enabled}
                onChange={e => update('email_enabled', e.target.checked)}
                style={{ width: '16px', height: '16px', cursor: 'pointer' }}
              />
              <label htmlFor="email_enabled" style={{ fontSize: '14px', color: '#374151', cursor: 'pointer' }}>
                Enable email digest
              </label>
            </div>

            <div style={{ marginBottom: '14px' }}>
              <label style={labelStyle}>
                Minimum conviction for alert: <strong>{Math.round(prefs.min_conviction_for_alert * 100)}%</strong>
              </label>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={prefs.min_conviction_for_alert}
                onChange={e => update('min_conviction_for_alert', parseFloat(e.target.value))}
                style={{ width: '100%' }}
              />
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: '#9ca3af' }}>
                <span>0%</span><span>50%</span><span>100%</span>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <div>
                <label style={labelStyle}>Digest time</label>
                <input
                  type="time"
                  value={prefs.digest_time_local}
                  onChange={e => update('digest_time_local', e.target.value)}
                  style={inputStyle}
                />
              </div>
              <div>
                <label style={labelStyle}>Timezone</label>
                <select
                  value={prefs.timezone}
                  onChange={e => update('timezone', e.target.value)}
                  style={inputStyle}
                >
                  {['America/New_York', 'America/Chicago', 'America/Los_Angeles', 'Europe/London', 'Asia/Dubai'].map(tz => (
                    <option key={tz} value={tz}>{tz}</option>
                  ))}
                </select>
              </div>
            </div>
          </section>

          {/* Webhook section */}
          <section style={{ background: '#fff', border: '1px solid #e5e7eb', borderRadius: '8px', padding: '24px' }}>
            <h2 style={{ fontSize: '15px', fontWeight: 700, color: '#111827', marginTop: 0, marginBottom: '16px' }}>
              Webhook Push
            </h2>

            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '14px' }}>
              <input
                type="checkbox"
                id="webhook_enabled"
                checked={prefs.webhook_enabled}
                onChange={e => update('webhook_enabled', e.target.checked)}
                style={{ width: '16px', height: '16px', cursor: 'pointer' }}
              />
              <label htmlFor="webhook_enabled" style={{ fontSize: '14px', color: '#374151', cursor: 'pointer' }}>
                Enable webhook push
              </label>
            </div>

            <div style={{ marginBottom: '14px' }}>
              <label style={labelStyle}>Webhook URL (HTTPS only)</label>
              <input
                type="url"
                value={prefs.webhook_url}
                onChange={e => update('webhook_url', e.target.value)}
                placeholder="https://your-service.com/webhook"
                style={inputStyle}
              />
            </div>

            <div style={{ marginBottom: '16px' }}>
              <label style={labelStyle}>Webhook secret (for HMAC-SHA256 signature)</label>
              <input
                type="password"
                value={prefs.webhook_secret}
                onChange={e => update('webhook_secret', e.target.value)}
                placeholder="your-webhook-secret"
                style={inputStyle}
              />
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <button
                onClick={handleTestWebhook}
                disabled={webhookTesting || !prefs.webhook_url}
                style={{
                  padding: '8px 16px',
                  border: '1px solid #e5e7eb',
                  borderRadius: '6px',
                  background: '#fff',
                  color: '#374151',
                  fontSize: '13px',
                  cursor: prefs.webhook_url ? 'pointer' : 'not-allowed',
                  opacity: prefs.webhook_url ? 1 : 0.5,
                }}
              >
                {webhookTesting ? 'Sending…' : 'Test Webhook'}
              </button>
              {webhookStatus && (
                <span style={{
                  fontSize: '13px',
                  color: webhookStatus.startsWith('Delivered') ? '#16a34a' : '#dc2626',
                }}>
                  {webhookStatus}
                </span>
              )}
            </div>
          </section>

          {/* Save button */}
          <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '12px' }}>
            {saveMsg && (
              <span style={{ fontSize: '13px', color: saveMsg.startsWith('Error') ? '#dc2626' : '#16a34a' }}>
                {saveMsg}
              </span>
            )}
            <button
              onClick={handleSave}
              disabled={saving}
              style={{
                padding: '10px 24px',
                background: '#2563eb',
                color: '#fff',
                border: 'none',
                borderRadius: '6px',
                fontSize: '14px',
                fontWeight: 600,
                cursor: saving ? 'not-allowed' : 'pointer',
                opacity: saving ? 0.7 : 1,
              }}
            >
              {saving ? 'Saving…' : 'Save Settings'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
