import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(request: NextRequest): Promise<NextResponse> {
  const ticker = request.nextUrl.searchParams.get('ticker') ?? ''
  const daysForward = request.nextUrl.searchParams.get('days_forward') ?? '30'
  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/signal/accuracy?ticker=${encodeURIComponent(ticker)}&days_forward=${daysForward}`,
      { signal: AbortSignal.timeout(10_000) },
    )
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ error: 'upstream unavailable' }, { status: 502 })
  }
}
