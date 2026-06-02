import { NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function POST(): Promise<NextResponse> {
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/notifications/test-webhook`, {
      method: 'POST',
      signal: AbortSignal.timeout(15_000),
    })
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ error: 'upstream unavailable' }, { status: 502 })
  }
}
