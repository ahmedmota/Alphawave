import os
from pathlib import Path

import duckdb
from loguru import logger

_DB_PATH = Path(os.getenv("DUCKDB_PATH", "./data/quant_terminal.db"))

# One sequence per table — idempotent via IF NOT EXISTS.
_SEQUENCES = """
CREATE SEQUENCE IF NOT EXISTS seq_ohlcv                    START 1;
CREATE SEQUENCE IF NOT EXISTS seq_research_reports         START 1;
CREATE SEQUENCE IF NOT EXISTS seq_backtest_results         START 1;
CREATE SEQUENCE IF NOT EXISTS seq_signals                  START 1;
CREATE SEQUENCE IF NOT EXISTS seq_watchlist                START 1;
CREATE SEQUENCE IF NOT EXISTS seq_pattern_analyses         START 1;
CREATE SEQUENCE IF NOT EXISTS seq_post_mortems             START 1;
CREATE SEQUENCE IF NOT EXISTS seq_notification_preferences START 1;
CREATE SEQUENCE IF NOT EXISTS seq_notification_log         START 1;
"""

_TABLES = """
CREATE TABLE IF NOT EXISTS ohlcv (
    id         INTEGER  DEFAULT nextval('seq_ohlcv') PRIMARY KEY,
    ticker     VARCHAR  NOT NULL,
    date       DATE     NOT NULL,
    open       DOUBLE   NOT NULL,
    high       DOUBLE   NOT NULL,
    low        DOUBLE   NOT NULL,
    close      DOUBLE   NOT NULL,
    volume     BIGINT   NOT NULL,
    source     VARCHAR  DEFAULT 'alpaca',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (ticker, date)
);

CREATE TABLE IF NOT EXISTS research_reports (
    id                       INTEGER   DEFAULT nextval('seq_research_reports') PRIMARY KEY,
    ticker                   VARCHAR   NOT NULL,
    gaps_detected            JSON      NOT NULL,
    coverage_score           DOUBLE    NOT NULL,
    red_flags                JSON      DEFAULT '[]',
    what_to_investigate_next JSON      DEFAULT '[]',
    directional_view         JSON,
    created_at               TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS backtest_results (
    id           INTEGER   DEFAULT nextval('seq_backtest_results') PRIMARY KEY,
    ticker       VARCHAR   NOT NULL,
    strategy     VARCHAR   NOT NULL,
    params       JSON      NOT NULL,
    total_return DOUBLE,
    sharpe_ratio DOUBLE,
    max_drawdown DOUBLE,
    win_rate     DOUBLE,
    metrics      JSON,
    created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS signals (
    id                 INTEGER   DEFAULT nextval('seq_signals') PRIMARY KEY,
    ticker             VARCHAR   NOT NULL,
    direction          VARCHAR   NOT NULL,
    conviction         DOUBLE    NOT NULL,
    entry_price        DOUBLE,
    stop_loss          DOUBLE,
    take_profit        DOUBLE,
    kelly_fraction     DOUBLE,
    research_report_id INTEGER   REFERENCES research_reports(id),
    created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at         TIMESTAMP
);

CREATE TABLE IF NOT EXISTS watchlist (
    id       INTEGER   DEFAULT nextval('seq_watchlist') PRIMARY KEY,
    ticker   VARCHAR   NOT NULL UNIQUE,
    notes    TEXT,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS pattern_analyses (
    id                  INTEGER   DEFAULT nextval('seq_pattern_analyses') PRIMARY KEY,
    ticker              VARCHAR   NOT NULL,
    detected_pattern    VARCHAR,
    pattern_confidence  DOUBLE,
    pattern_implication VARCHAR,
    chart_image_url     VARCHAR,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS post_mortems (
    id                    INTEGER   DEFAULT nextval('seq_post_mortems') PRIMARY KEY,
    signal_id             INTEGER   REFERENCES signals(id),
    ticker                VARCHAR   NOT NULL,
    prediction_direction  VARCHAR   NOT NULL,
    actual_direction      VARCHAR,
    prediction_conviction DOUBLE,
    actual_return_30d     DOUBLE,
    grade                 VARCHAR,
    narrative             VARCHAR(600),
    graded_at             TIMESTAMP,
    created_at            TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_preferences (
    id              INTEGER   DEFAULT nextval('seq_notification_preferences') PRIMARY KEY,
    email_address   VARCHAR   NOT NULL UNIQUE,
    webhook_url     VARCHAR,
    webhook_secret  VARCHAR,
    digest_enabled  BOOLEAN   DEFAULT TRUE,
    webhook_enabled BOOLEAN   DEFAULT FALSE,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS notification_log (
    id                INTEGER   DEFAULT nextval('seq_notification_log') PRIMARY KEY,
    notification_type VARCHAR   NOT NULL,
    recipient         VARCHAR   NOT NULL,
    signal_id         INTEGER,
    status            VARCHAR   NOT NULL,
    error_message     VARCHAR,
    sent_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_ohlcv_ticker_date        ON ohlcv(ticker, date);
CREATE INDEX IF NOT EXISTS idx_research_reports_ticker  ON research_reports(ticker);
CREATE INDEX IF NOT EXISTS idx_research_reports_created ON research_reports(created_at);
CREATE INDEX IF NOT EXISTS idx_signals_ticker           ON signals(ticker);
CREATE INDEX IF NOT EXISTS idx_signals_created          ON signals(created_at);
CREATE INDEX IF NOT EXISTS idx_pattern_analyses_ticker  ON pattern_analyses(ticker);
CREATE INDEX IF NOT EXISTS idx_post_mortems_ticker      ON post_mortems(ticker);
CREATE INDEX IF NOT EXISTS idx_notification_log_status  ON notification_log(status);
"""


def _existing_columns(conn: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_name = ?",
        [table],
    ).fetchall()
    return {r[0] for r in rows}


def run_migrations(db_path: str | None = None) -> None:
    """Add columns introduced after the initial schema. Idempotent."""
    path = Path(db_path) if db_path else _DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(path))
    try:
        sig_cols = _existing_columns(conn, "signals")
        for col, ddl in [
            ("suggested_position_size", "DOUBLE"),
            ("var_95_1d",              "DOUBLE"),
            ("key_catalysts",          "JSON"),
            ("risk_flags",             "JSON"),
            ("debate_transcript",      "TEXT"),
            ("rationale",              "TEXT"),
        ]:
            if col not in sig_cols:
                conn.execute(f"ALTER TABLE signals ADD COLUMN {col} {ddl}")
                logger.info(f"Migration: signals.{col} added")

        wl_cols = _existing_columns(conn, "watchlist")
        if "last_research_at" not in wl_cols:
            conn.execute("ALTER TABLE watchlist ADD COLUMN last_research_at TIMESTAMP")
            logger.info("Migration: watchlist.last_research_at added")

        pm_cols = _existing_columns(conn, "post_mortems")
        for col, ddl in [
            ("spy_return_pct",      "DOUBLE"),
            ("alpha_pct",           "DOUBLE"),
            ("directional_correct", "BOOLEAN"),
        ]:
            if col not in pm_cols:
                conn.execute(f"ALTER TABLE post_mortems ADD COLUMN {col} {ddl}")
                logger.info(f"Migration: post_mortems.{col} added")

        np_cols = _existing_columns(conn, "notification_preferences")
        for col, ddl in [
            ("min_conviction_for_alert", "DOUBLE DEFAULT 0.6"),
            ("digest_time_local",        "VARCHAR DEFAULT '07:00'"),
            ("timezone",                 "VARCHAR DEFAULT 'America/New_York'"),
        ]:
            if col not in np_cols:
                conn.execute(f"ALTER TABLE notification_preferences ADD COLUMN {col} {ddl}")
                logger.info(f"Migration: notification_preferences.{col} added")
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Create all tables, indexes, and run migrations. Safe to call multiple times."""
    path = Path(db_path) if db_path else _DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(path))
    try:
        for block in (_SEQUENCES, _TABLES, _INDEXES):
            for statement in block.strip().split(";"):
                stmt = statement.strip()
                if stmt:
                    conn.execute(stmt)
    finally:
        conn.close()
    run_migrations(db_path)
    logger.info(f"DuckDB schema initialised at {path}")
