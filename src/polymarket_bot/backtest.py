from __future__ import annotations

from .config import BotConfig
from .models import BacktestResult, BacktestTrade, MarketObservation, Side
from .strategy import ThresholdCryptoStrategy


def settle_trade(side: Side, entry_prob: float, size: float, realized_yes_prob: float) -> float:
    if side == Side.BUY_YES:
        return size * (realized_yes_prob - entry_prob)
    if side == Side.BUY_NO:
        no_entry = 1.0 - entry_prob
        realized_no_prob = 1.0 - realized_yes_prob
        return size * (realized_no_prob - no_entry)
    return 0.0


def compute_max_drawdown(equity_curve: list[float]) -> float:
    peak = 0.0
    max_drawdown = 0.0
    for equity in equity_curve:
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    return max_drawdown


def run_backtest(observations: list[MarketObservation], config: BotConfig) -> BacktestResult:
    strategy = ThresholdCryptoStrategy(config)
    trades: list[BacktestTrade] = []
    cash = config.paper_starting_cash
    equity_curve = [cash]

    for index, obs in enumerate(observations[:-1]):
        signal = strategy.evaluate(obs)
        if signal.side == Side.HOLD:
            equity_curve.append(cash)
            continue

        next_obs = observations[index + 1]
        realized_yes_prob = 1.0 if next_obs.reference_price >= next_obs.threshold_price else 0.0
        position_size = min(config.max_position_notional, cash * 0.1)
        fee_drag = position_size * (config.fee_buffer_bps / 10000.0)
        pnl = settle_trade(signal.side, obs.market_prob, position_size, realized_yes_prob) - fee_drag
        cash += pnl
        trades.append(
            BacktestTrade(
                timestamp=obs.timestamp,
                side=signal.side,
                fill_prob=obs.market_prob,
                size=position_size,
                edge=signal.edge,
                pnl=pnl,
            )
        )
        equity_curve.append(cash)

    wins = sum(1 for trade in trades if trade.pnl > 0)
    win_rate = wins / len(trades) if trades else 0.0

    return BacktestResult(
        trades=trades,
        total_pnl=cash - config.paper_starting_cash,
        win_rate=win_rate,
        final_cash=cash,
        max_drawdown=compute_max_drawdown(equity_curve),
    )
