from __future__ import annotations

from datetime import timezone

from .config import BotConfig
from .models import MarketObservation, RiskCheckResult, Side
from .storage import StateStore


class RiskManager:
    def __init__(self, config: BotConfig, store: StateStore) -> None:
        self.config = config
        self.store = store

    def assess(self, observation: MarketObservation, action: Side, suggested_notional: float) -> RiskCheckResult:
        if action == Side.HOLD or suggested_notional <= 0:
            return RiskCheckResult(False, 0.0, "No actionable signal.")

        if observation.liquidity is not None and observation.liquidity < self.config.min_liquidity:
            return RiskCheckResult(False, 0.0, "Market liquidity is below configured minimum.")

        if observation.best_bid is not None and observation.best_ask is not None:
            spread = observation.best_ask - observation.best_bid
            if spread > self.config.max_spread:
                return RiskCheckResult(False, 0.0, "Bid-ask spread exceeds configured maximum.")

        if observation.end_date is not None:
            hours_left = (observation.end_date - observation.timestamp.astimezone(timezone.utc)).total_seconds() / 3600.0
            if hours_left < self.config.min_hours_to_expiry:
                return RiskCheckResult(False, 0.0, "Market is too close to expiry for configured risk limits.")

        current_exposure = self.store.get_open_exposure()
        capacity = max(self.config.max_open_exposure - current_exposure, 0.0)
        capped_notional = min(suggested_notional, self.config.max_position_notional, capacity)
        if capped_notional <= 0:
            return RiskCheckResult(False, 0.0, "Open exposure is already at the configured limit.")

        if self.store.get_today_live_pnl_proxy() <= -abs(self.config.max_daily_loss):
            return RiskCheckResult(False, 0.0, "Daily loss cap reached.")

        return RiskCheckResult(True, capped_notional, "Risk checks passed.")
