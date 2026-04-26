from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class Side(str, Enum):
    BUY_YES = "buy_yes"
    BUY_NO = "buy_no"
    HOLD = "hold"


@dataclass(slots=True)
class MarketObservation:
    timestamp: datetime
    reference_price: float
    threshold_price: float
    market_prob: float
    market_id: str = ""
    slug: str = ""
    question: str = ""
    end_date: datetime | None = None
    yes_token_id: str = ""
    no_token_id: str = ""
    fee_rate_bps: float = 0.0
    best_bid: float | None = None
    best_ask: float | None = None
    liquidity: float | None = None
    volume_24hr: float | None = None
    neg_risk: bool = False


@dataclass(slots=True)
class StrategySignal:
    side: Side
    model_prob: float
    edge: float
    confidence: float
    reason: str


@dataclass(slots=True)
class Position:
    side: Side
    entry_prob: float
    size: float


@dataclass(slots=True)
class BacktestTrade:
    timestamp: datetime
    side: Side
    fill_prob: float
    size: float
    edge: float
    pnl: float


@dataclass(slots=True)
class BacktestResult:
    trades: list[BacktestTrade]
    total_pnl: float
    win_rate: float
    final_cash: float
    max_drawdown: float


@dataclass(slots=True)
class RiskCheckResult:
    allowed: bool
    capped_notional: float
    reason: str


@dataclass(slots=True)
class OrderIntent:
    market_id: str
    market_slug: str
    action: Side
    token_id: str
    notional: float
    price: float
    size: float
    order_type: str
    live: bool


@dataclass(slots=True)
class ExecutionResult:
    submitted: bool
    status: str
    order_id: str = ""
    message: str = ""
