import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(request: NextRequest): Promise<NextResponse> {
  const ticker = request.nextUrl.searchParams.get('ticker') ?? ''
  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/signal/latest?ticker=${encodeURIComponent(ticker)}`,
      { signal: AbortSignal.timeout(10_000) },
    )
    if (upstream.status === 404) {
      return NextResponse.json(null, { status: 404 })
    }
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json(null, { status: 502 })
  }
}
