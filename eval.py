"""
eval.py — Agent evaluation harness (W2.5)

Usage:
  python eval.py <agent_name> [--tickers AAPL,NVDA,...] [--hit-rate]

Examples:
  python eval.py fundamental_agent
  python eval.py pattern_agent --hit-rate
  python eval.py fundamental_agent --tickers AAPL,NVDA,MSFT

Outputs to: eval/<agent_name>/<git_sha>/<ticker>.json
"""

import argparse
import asyncio
import importlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
load_dotenv(".env")

TEST_TICKERS = ["AAPL", "NVDA", "MSFT", "TSLA", "JPM", "XOM", "KO", "UNH", "BA", "DIS"]


def _git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], text=True
        ).strip()
    except Exception:
        return "unknown"


def _load_agent(agent_name: str):
    """
    Import agent function from src/agents/.
    Tries the following resolution order:
      1. src.agents.<agent_name>  with attribute 'run'
      2. src.agents.<agent_name>  with attribute 'run_<agent_name>'
      3. src.agents.<base>        with attribute 'run' (base = agent_name minus '_agent' suffix)
      4. src.agents.<base>        with attribute 'run_<base>_agent'
    Returns None if nothing resolves (graceful for pre-built agents).
    """
    base = agent_name[: -len("_agent")] if agent_name.endswith("_agent") else agent_name
    candidates = [
        (f"src.agents.{agent_name}", "run"),
        (f"src.agents.{agent_name}", f"run_{agent_name}"),
        (f"src.agents.{base}", "run"),
        (f"src.agents.{base}", f"run_{base}_agent"),
    ]
    for module_path, fn_name in candidates:
        try:
            mod = importlib.import_module(module_path)
            fn = getattr(mod, fn_name, None)
            if fn is not None:
                return fn
        except ModuleNotFoundError:
            continue
    return None


async def _run_one(agent_fn, ticker: str, out_dir: Path) -> dict:
    start = datetime.now()
    try:
        output = await agent_fn(ticker)
        latency_ms = (datetime.now() - start).total_seconds() * 1000
        result = {
            "ticker": ticker,
            "output": output.model_dump() if hasattr(output, "model_dump") else output,
            "latency_ms": round(latency_ms, 1),
            "timestamp": start.isoformat(),
            "error": None,
        }
    except Exception as exc:
        latency_ms = (datetime.now() - start).total_seconds() * 1000
        result = {
            "ticker": ticker,
            "output": None,
            "latency_ms": round(latency_ms, 1),
            "timestamp": start.isoformat(),
            "error": str(exc),
        }

    (out_dir / f"{ticker}.json").write_text(json.dumps(result, indent=2))
    return result


def _print_summary(agent_name: str, results: list[dict]) -> None:
    successes = [r for r in results if r["error"] is None]
    failures = [r for r in results if r["error"] is not None]

    print(f"\n{'='*60}")
    print(f"Agent: {agent_name}")
    print(f"Tickers: {len(results)}  |  Success: {len(successes)}  |  Failed: {len(failures)}")

    if successes:
        latencies = sorted(r["latency_ms"] for r in successes)
        avg = sum(latencies) / len(latencies)
        p95 = latencies[int(len(latencies) * 0.95)] if len(latencies) >= 20 else latencies[-1]
        print(f"Latency — avg: {avg:.0f}ms  |  p95: {p95:.0f}ms  |  max: {latencies[-1]:.0f}ms")

    if failures:
        print("\nFailures:")
        for r in failures:
            print(f"  {r['ticker']}: {r['error']}")
    print("="*60)


def _hit_rate_report(results: list[dict]) -> None:
    """
    For Pattern Agent: count tickers where detected_pattern is not None.
    BRD §5.1 exit criterion: ≥30% hit rate.
    """
    total = len(results)
    hits = 0
    for r in results:
        if r["error"] is None and r["output"]:
            pattern = r["output"].get("detected_pattern")
            if pattern is not None:
                hits += 1
                print(f"  {r['ticker']}: {pattern}")
            else:
                print(f"  {r['ticker']}: (no pattern)")
        else:
            print(f"  {r['ticker']}: ERROR — {r.get('error', '?')}")

    rate = hits / total if total else 0.0
    threshold = 0.30
    status = "✓ PASS" if rate >= threshold else "✗ FAIL"
    print(f"\nPattern hit rate: {hits}/{total} = {rate:.0%}  [threshold ≥{threshold:.0%}]  {status}")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Agent evaluation harness")
    parser.add_argument("agent_name", help="Agent module name under src/agents/")
    parser.add_argument(
        "--tickers",
        default=",".join(TEST_TICKERS),
        help="Comma-separated ticker list (default: all 10 test tickers)",
    )
    parser.add_argument(
        "--hit-rate",
        action="store_true",
        help="Print Pattern Agent hit-rate report after run",
    )
    args = parser.parse_args()

    tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    sha = _git_sha()
    out_dir = Path("eval") / args.agent_name / sha
    out_dir.mkdir(parents=True, exist_ok=True)

    agent_fn = _load_agent(args.agent_name)
    if agent_fn is None:
        print(f"Agent module src/agents/{args.agent_name}.py not found.")
        print("This is expected before agents are implemented (W3+).")
        print(f"Output directory created: {out_dir}")
        sys.exit(0)

    print(f"Running {args.agent_name} on {len(tickers)} tickers  [sha={sha}]")
    print(f"Output → {out_dir}/\n")

    results = []
    for ticker in tickers:
        result = await _run_one(agent_fn, ticker, out_dir)
        if result["error"]:
            print(f"  ✗ {ticker} ({result['latency_ms']:.0f}ms) — {result['error']}")
        else:
            print(f"  ✓ {ticker} ({result['latency_ms']:.0f}ms)")
        results.append(result)

    _print_summary(args.agent_name, results)

    if args.hit_rate:
        print("\nPattern hit-rate breakdown:")
        _hit_rate_report(results)


if __name__ == "__main__":
    asyncio.run(main())
