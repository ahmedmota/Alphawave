import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function DELETE(
  _request: NextRequest,
  { params }: { params: Promise<{ ticker: string }> },
): Promise<NextResponse> {
  const { ticker } = await params
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/watchlist/${ticker}`, {
      method: 'DELETE',
      signal: AbortSignal.timeout(10_000),
    })
    if (upstream.status === 204) {
      return new NextResponse(null, { status: 204 })
    }
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ detail: 'Proxy error' }, { status: 502 })
  }
}

export async function POST(
  _request: NextRequest,
  { params }: { params: Promise<{ ticker: string }> },
): Promise<NextResponse> {
  const { ticker } = await params
  try {
    const upstream = await fetch(`${BACKEND}/api/v1/watchlist/${ticker}/research`, {
      method: 'POST',
      signal: AbortSignal.timeout(10_000),
    })
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ detail: 'Proxy error' }, { status: 502 })
  }
}
