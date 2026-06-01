"""
Phase 2 backtest tests — W7.1-W7.4 coverage.

Tests:
- run_momentum_backtest: happy path, zero-trades, insufficient data, NaN guard
- backtest_repo: save/load round-trip, max_age_days cutoff
- POST /api/v1/backtest: endpoint happy path + edge cases (mocked dependencies)
"""

import asyncio
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.models.backtest_schemas import BacktestParameters, BacktestResult, EquityPoint
from src.quant.backtest import run_momentum_backtest

# ── Fixtures ──────────────────────────────────────────────────────────────────

def _make_ohlcv(n: int = 800, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.date_range("2019-01-01", periods=n, freq="B")
    close = (rng.standard_normal(n).cumsum() * 2 + 200).clip(min=10)
    return pd.DataFrame({"close": close}, index=dates)


def _minimal_backtest_result(**overrides) -> BacktestResult:
    defaults = dict(
        ticker="TEST",
        strategy_type="momentum",
        params={"lookback_months": 12, "holding_days": 20},
        total_return=5.0,
        annualized_return=5.0,
        sharpe_ratio=1.1,
        sortino_ratio=1.3,
        max_drawdown=-5.0,
        win_rate=0.6,
        profit_factor=1.5,
        num_trades=5,
        avg_trade_return=1.0,
        benchmark_return=3.0,
        outperformance=2.0,
        equity_curve=[],
        start_date="2020-01-01",
        end_date="2023-01-01",
    )
    defaults.update(overrides)
    return BacktestResult(**defaults)


# ── run_momentum_backtest ──────────────────────────────────────────────────────

class TestRunMomentumBacktest:
    def test_happy_path_returns_valid_result(self):
        df = _make_ohlcv(800)
        result = run_momentum_backtest(df, lookback_months=12, holding_days=20)
        assert isinstance(result.sharpe_ratio, float)
        assert not (result.sharpe_ratio != result.sharpe_ratio)  # not NaN
        assert result.num_trades >= 0
        assert len(result.equity_curve) == len(df)
        assert result.start_date != ""
        assert result.end_date != ""

    def test_insufficient_data_raises_value_error(self):
        df = _make_ohlcv(100)
        with pytest.raises(ValueError, match="INSUFFICIENT_DATA"):
            run_momentum_backtest(df, lookback_months=6, holding_days=10)

    def test_zero_trades_returns_result_with_warning(self):
        df = _make_ohlcv(800)
        result = run_momentum_backtest(df, lookback_months=12, holding_days=20, entry_threshold=0.99)
        assert result.num_trades == 0
        assert result.total_return == 0.0
        assert result.warning is not None
        assert "No trades" in result.warning
        assert len(result.equity_curve) == len(df)

    def test_no_nan_in_metrics_for_normal_data(self):
        df = _make_ohlcv(800, seed=7)
        result = run_momentum_backtest(df)
        for field in ("sharpe_ratio", "sortino_ratio", "max_drawdown", "total_return",
                      "annualized_return", "win_rate", "profit_factor", "avg_trade_return"):
            val = getattr(result, field)
            assert val == val, f"{field} is NaN"
            assert val != float("inf") and val != float("-inf"), f"{field} is Inf"

    def test_all_wins_profit_factor_capped(self):
        """If all trades are winners, profit_factor must not be 0 (the fallback)."""
        rng = np.random.default_rng(1)
        dates = pd.date_range("2019-01-01", periods=800, freq="B")
        # Strictly rising series so every momentum entry is profitable
        close = pd.Series(np.arange(1, 801, dtype=float) * 1.0, index=dates)
        df = pd.DataFrame({"close": close})
        result = run_momentum_backtest(df, lookback_months=6, holding_days=10, entry_threshold=0.0)
        if result.num_trades > 0 and result.win_rate == 1.0:
            assert result.profit_factor != 0.0, "all-wins profit_factor must be 999.0, not 0.0"

    def test_date_range_filter_respected(self):
        df = _make_ohlcv(800)
        result = run_momentum_backtest(
            df, lookback_months=6, holding_days=10,
            start_date="2021-01-01", end_date="2022-01-01",
        )
        assert result.start_date >= "2021-01-01"
        assert result.end_date <= "2022-01-01"

    def test_equity_curve_starts_near_initial_capital(self):
        df = _make_ohlcv(800)
        result = run_momentum_backtest(df, initial_capital=50_000.0)
        assert len(result.equity_curve) > 0
        assert abs(result.equity_curve[0].value - 50_000.0) < 1000


# ── backtest_repo ──────────────────────────────────────────────────────────────

@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    """Create a fresh DuckDB at a temp path and point the repo at it."""
    db_file = str(tmp_path / "test.db")
    monkeypatch.setenv("DUCKDB_PATH", db_file)
    from src.db.schema import init_db
    init_db(db_path=db_file)
    return db_file


class TestBacktestRepo:
    def test_save_and_load_round_trip(self, tmp_db):
        from src.db.backtest_repo import get_backtest_by_id, save_backtest

        r = _minimal_backtest_result(
            equity_curve=[EquityPoint(date="2020-01-02", value=100100.0, benchmark=100050.0)]
        )
        row_id = asyncio.run(save_backtest(r))
        assert isinstance(row_id, int)

        loaded = get_backtest_by_id(row_id)
        assert loaded is not None
        assert loaded.ticker == "TEST"
        assert loaded.sharpe_ratio == pytest.approx(1.1)
        assert len(loaded.equity_curve) == 1
        assert loaded.equity_curve[0].benchmark == pytest.approx(100050.0)

    def test_get_by_id_returns_none_for_missing(self, tmp_db):
        from src.db.backtest_repo import get_backtest_by_id
        assert get_backtest_by_id(9999) is None

    def test_get_latest_backtest_returns_most_recent(self, tmp_db):
        from src.db.backtest_repo import get_latest_backtest, save_backtest

        r1 = _minimal_backtest_result(sharpe_ratio=0.5)
        r2 = _minimal_backtest_result(sharpe_ratio=1.5)
        asyncio.run(save_backtest(r1))
        asyncio.run(save_backtest(r2))

        latest = get_latest_backtest("TEST", max_age_days=365)
        assert latest is not None
        assert latest.sharpe_ratio == pytest.approx(1.5)

    def test_get_latest_backtest_returns_none_when_empty(self, tmp_db):
        from src.db.backtest_repo import get_latest_backtest
        assert get_latest_backtest("NOSUCHTIC", max_age_days=30) is None

    def test_get_latest_backtest_respects_max_age(self, tmp_db):
        """Rows in the DB but older than cutoff should not be returned."""
        from src.db.backtest_repo import get_latest_backtest, save_backtest
        import duckdb

        r = _minimal_backtest_result()
        row_id = asyncio.run(save_backtest(r))

        # Backdate the row to 60 days ago
        conn = duckdb.connect(tmp_db)
        conn.execute(
            "UPDATE backtest_results SET created_at = created_at - INTERVAL 60 DAY WHERE id = ?",
            [row_id],
        )
        conn.close()

        assert get_latest_backtest("TEST", max_age_days=30) is None


# ── API endpoint (mocked) ──────────────────────────────────────────────────────

@pytest.fixture()
def client(tmp_db):
    """FastAPI TestClient with a fresh DB."""
    os.environ.setdefault("OPENAI_API_KEY", "test-key")
    os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
    from fastapi.testclient import TestClient
    from src.api.main import create_app
    return TestClient(create_app())


class TestBacktestEndpoint:
    def test_post_backtest_happy_path(self, tmp_db):
        """POST /api/v1/backtest returns valid BacktestResult JSON."""
        mock_df = _make_ohlcv(800)
        mock_result = run_momentum_backtest(mock_df)
        mock_result.ticker = "AAPL"

        with (
            patch("src.api.routes.backtest._ensure_ohlcv", new=AsyncMock(return_value=mock_df)),
            patch("src.api.routes.backtest.save_backtest", new=AsyncMock(return_value=42)),
        ):
            os.environ.setdefault("OPENAI_API_KEY", "test-key")
            os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
            from fastapi.testclient import TestClient
            from src.api.main import create_app
            c = TestClient(create_app())
            resp = c.post("/api/v1/backtest", json={
                "ticker": "AAPL",
                "lookback_months": 12,
                "holding_days": 20,
                "entry_threshold": 0.0,
            })
        assert resp.status_code == 200
        data = resp.json()
        assert data["ticker"] == "AAPL"
        assert "sharpe_ratio" in data
        assert "X-Backtest-Duration-Ms" in resp.headers

    def test_post_backtest_insufficient_data_returns_422(self, tmp_db):
        """Empty DataFrame (no OHLCV data) → 422 INSUFFICIENT_DATA."""
        empty_df = pd.DataFrame()

        with patch("src.api.routes.backtest._ensure_ohlcv", new=AsyncMock(return_value=empty_df)):
            os.environ.setdefault("OPENAI_API_KEY", "test-key")
            os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
            from fastapi.testclient import TestClient
            from src.api.main import create_app
            c = TestClient(create_app())
            resp = c.post("/api/v1/backtest", json={
                "ticker": "AAPL",
                "lookback_months": 12,
                "holding_days": 20,
                "entry_threshold": 0.0,
            })
        assert resp.status_code == 422
        assert resp.json()["detail"]["code"] == "INSUFFICIENT_DATA"

    def test_get_backtest_not_found_returns_404(self, tmp_db):
        os.environ.setdefault("OPENAI_API_KEY", "test-key")
        os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
        from fastapi.testclient import TestClient
        from src.api.main import create_app
        c = TestClient(create_app())
        resp = c.get("/api/v1/backtest/99999")
        assert resp.status_code == 404

    def test_grid_search_returns_expected_combo_count(self, tmp_db):
        """3×3 grid returns 9 results."""
        mock_df = _make_ohlcv(800)

        with (
            patch("src.api.routes.backtest._ensure_ohlcv", new=AsyncMock(return_value=mock_df)),
            patch("src.api.routes.backtest.save_backtest", new=AsyncMock(return_value=1)),
        ):
            os.environ.setdefault("OPENAI_API_KEY", "test-key")
            os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
            from fastapi.testclient import TestClient
            from src.api.main import create_app
            c = TestClient(create_app())
            resp = c.post("/api/v1/backtest/grid", json={
                "ticker": "AAPL",
                "lookback_months": [3, 6, 12],
                "holding_days": [10, 20, 30],
                "entry_threshold": 0.0,
            })
        assert resp.status_code == 200
        assert len(resp.json()["results"]) == 9

    def test_grid_search_rejects_over_16_combos(self, tmp_db):
        os.environ.setdefault("OPENAI_API_KEY", "test-key")
        os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
        from fastapi.testclient import TestClient
        from src.api.main import create_app
        c = TestClient(create_app())
        resp = c.post("/api/v1/backtest/grid", json={
            "ticker": "AAPL",
            "lookback_months": [3, 6, 9, 12, 18],
            "holding_days": [5, 10, 20, 30],
        })
        assert resp.status_code == 422
