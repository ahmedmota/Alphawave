import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function POST(request: NextRequest): Promise<NextResponse> {
  const ticker = request.nextUrl.searchParams.get('ticker') ?? ''

  try {
    const upstream = await fetch(
      `${BACKEND}/api/gap?ticker=${encodeURIComponent(ticker)}`,
      { method: 'POST', signal: AbortSignal.timeout(150_000) },
    )
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch (err) {
    const timedOut = err instanceof Error && err.name === 'TimeoutError'
    return NextResponse.json(
      { detail: timedOut ? 'Analysis timed out — large filing, retry in a moment' : 'Proxy error' },
      { status: timedOut ? 504 : 502 },
    )
  }
}
