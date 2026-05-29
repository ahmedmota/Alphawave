import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(
  _request: NextRequest,
  { params }: { params: Promise<{ id: string }> },
): Promise<NextResponse> {
  const { id } = await params

  try {
    const upstream = await fetch(`${BACKEND}/api/v1/backtest/${id}`, {
      signal: AbortSignal.timeout(10_000),
    })
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch (err) {
    const timedOut = err instanceof Error && err.name === 'TimeoutError'
    return NextResponse.json(
      { detail: timedOut ? 'Request timed out' : 'Proxy error' },
      { status: timedOut ? 504 : 502 },
    )
  }
}
