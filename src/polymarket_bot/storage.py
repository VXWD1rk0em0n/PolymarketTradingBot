from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from .models import ExecutionResult, MarketObservation, OrderIntent


SCHEMA = """
CREATE TABLE IF NOT EXISTS market_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    market_id TEXT NOT NULL,
    slug TEXT NOT NULL,
    question TEXT NOT NULL,
    reference_price REAL NOT NULL,
    threshold_price REAL NOT NULL,
    market_prob REAL NOT NULL,
    best_bid REAL,
    best_ask REAL,
    liquidity REAL,
    volume_24hr REAL
);

CREATE TABLE IF NOT EXISTS decisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    market_id TEXT NOT NULL,
    slug TEXT NOT NULL,
    action TEXT NOT NULL,
    suggested_notional REAL NOT NULL,
    allowed INTEGER NOT NULL,
    reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    market_id TEXT NOT NULL,
    slug TEXT NOT NULL,
    action TEXT NOT NULL,
    token_id TEXT NOT NULL,
    notional REAL NOT NULL,
    price REAL NOT NULL,
    size REAL NOT NULL,
    live INTEGER NOT NULL,
    status TEXT NOT NULL,
    order_id TEXT NOT NULL,
    message TEXT NOT NULL
);
"""


class StateStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def init(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def record_observation(self, obs: MarketObservation) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO market_observations (
                    timestamp, market_id, slug, question, reference_price,
                    threshold_price, market_prob, best_bid, best_ask, liquidity, volume_24hr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    obs.timestamp.isoformat(),
                    obs.market_id,
                    obs.slug,
                    obs.question,
                    obs.reference_price,
                    obs.threshold_price,
                    obs.market_prob,
                    obs.best_bid,
                    obs.best_ask,
                    obs.liquidity,
                    obs.volume_24hr,
                ),
            )

    def record_decision(self, market_id: str, slug: str, action: str, suggested_notional: float, allowed: bool, reason: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO decisions (created_at, market_id, slug, action, suggested_notional, allowed, reason)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    market_id,
                    slug,
                    action,
                    suggested_notional,
                    1 if allowed else 0,
                    reason,
                ),
            )

    def record_order(self, intent: OrderIntent, result: ExecutionResult) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO orders (
                    created_at, market_id, slug, action, token_id, notional, price, size,
                    live, status, order_id, message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    datetime.now(timezone.utc).isoformat(),
                    intent.market_id,
                    intent.market_slug,
                    intent.action.value,
                    intent.token_id,
                    intent.notional,
                    intent.price,
                    intent.size,
                    1 if intent.live else 0,
                    result.status,
                    result.order_id,
                    result.message,
                ),
            )

    def get_open_exposure(self) -> float:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(notional), 0.0)
                FROM orders
                WHERE status IN ('paper_recorded', 'submitted', 'accepted')
                """
            ).fetchone()
        return float(row[0] if row else 0.0)

    def get_today_live_pnl_proxy(self) -> float:
        # Conservative placeholder until fills/settlements are tracked.
        return 0.0

    def summarize(self) -> dict[str, float | int]:
        with self.connect() as conn:
            decisions = conn.execute("SELECT COUNT(*) FROM decisions").fetchone()
            orders = conn.execute("SELECT COUNT(*) FROM orders").fetchone()
            observations = conn.execute("SELECT COUNT(*) FROM market_observations").fetchone()
        return {
            "decisions": int(decisions[0] if decisions else 0),
            "orders": int(orders[0] if orders else 0),
            "observations": int(observations[0] if observations else 0),
            "open_exposure": self.get_open_exposure(),
        }
