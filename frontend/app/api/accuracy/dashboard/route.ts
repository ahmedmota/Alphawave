import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(request: NextRequest): Promise<NextResponse> {
  const days = request.nextUrl.searchParams.get('days') ?? '90'
  try {
    const upstream = await fetch(
      `${BACKEND}/api/v1/accuracy/dashboard?days=${days}`,
      { signal: AbortSignal.timeout(10_000) },
    )
    const data: unknown = await upstream.json()
    return NextResponse.json(data, { status: upstream.status })
  } catch {
    return NextResponse.json({ error: 'upstream unavailable' }, { status: 502 })
  }
}
