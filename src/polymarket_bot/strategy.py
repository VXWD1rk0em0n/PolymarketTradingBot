from __future__ import annotations

import math
from datetime import timezone

from .config import BotConfig
from .models import MarketObservation, Side, StrategySignal


def logistic_probability(z_score: float) -> float:
    return 1.0 / (1.0 + math.exp(-z_score))


class ThresholdCryptoStrategy:
    """Model probability for threshold markets using time-scaled distance to threshold."""

    def __init__(self, config: BotConfig) -> None:
        self.config = config

    def evaluate(self, obs: MarketObservation) -> StrategySignal:
        time_to_expiry_years = 7.0 / 365.0
        if obs.end_date is not None:
            now = obs.timestamp.astimezone(timezone.utc)
            time_to_expiry_seconds = max((obs.end_date - now).total_seconds(), 3600.0)
            time_to_expiry_years = max(time_to_expiry_seconds / (365.0 * 24.0 * 3600.0), 1.0 / 8760.0)

        denom = max(
            obs.threshold_price * self.config.model_volatility * math.sqrt(time_to_expiry_years),
            1.0,
        )
        z_score = (obs.reference_price - obs.threshold_price) / denom
        model_prob = logistic_probability(z_score)
        fee_penalty = max(self.config.fee_buffer_bps, obs.fee_rate_bps) / 10000.0
        edge = model_prob - obs.market_prob - fee_penalty
        confidence = min(abs(edge) / max(self.config.edge_threshold, 0.0001), 1.0)

        if edge >= self.config.edge_threshold:
            return StrategySignal(
                side=Side.BUY_YES,
                model_prob=model_prob,
                edge=edge,
                confidence=confidence,
                reason="Model probability is above market implied probability after fee buffer.",
            )

        if edge <= -self.config.edge_threshold:
            return StrategySignal(
                side=Side.BUY_NO,
                model_prob=model_prob,
                edge=edge,
                confidence=confidence,
                reason="Model probability is below market implied probability after fee buffer.",
            )

        return StrategySignal(
            side=Side.HOLD,
            model_prob=model_prob,
            edge=edge,
            confidence=confidence,
            reason="No sufficient edge after accounting for time-to-expiry and fees.",
        )
