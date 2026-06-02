import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(): Promise<NextResponse> {
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/notifications/preferences`, {
      signal: AbortSignal.timeout(10_000),
    })
    if (upstream.status === 404) return NextResponse.json(null, { status: 404 })
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ error: 'upstream unavailable' }, { status: 502 })
  }
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  let body: unknown
  try {
    body = await request.json()
  } catch {
    return NextResponse.json({ detail: 'Invalid request body' }, { status: 400 })
  }
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/notifications/preferences`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(10_000),
    })
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ error: 'upstream unavailable' }, { status: 502 })
  }
}
