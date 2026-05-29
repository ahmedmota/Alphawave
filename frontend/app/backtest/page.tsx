import BacktestClient from "./BacktestClient";

export const metadata = {
  title: "Backtest Terminal — AI Quant",
  description: "Momentum strategy backtester",
};

export default async function BacktestPage({
  searchParams,
}: {
  searchParams: Promise<{ ticker?: string | string[] }>;
}) {
  const params = await searchParams;
  const raw = params.ticker;
  const initialTicker = Array.isArray(raw) ? raw[0] : (raw ?? "");

  return <BacktestClient initialTicker={initialTicker} />;
}
