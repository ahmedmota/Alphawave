import { NextRequest, NextResponse } from 'next/server'

const BACKEND = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'

export async function GET(request: NextRequest): Promise<NextResponse> {
  const { searchParams } = request.nextUrl
  const upstream = new URL(`${BACKEND}/api/v1/reports`)
  searchParams.forEach((value, key) => upstream.searchParams.set(key, value))

  try {
    const res = await fetch(upstream.toString(), {
      signal: AbortSignal.timeout(10_000),
    })
    const data: unknown = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch {
    return NextResponse.json({ detail: 'Reports unavailable' }, { status: 502 })
  }
}
