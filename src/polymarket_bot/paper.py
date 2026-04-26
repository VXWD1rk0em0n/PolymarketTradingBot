from __future__ import annotations

from dataclasses import dataclass

from .config import BotConfig
from .models import MarketObservation, Side
from .strategy import ThresholdCryptoStrategy


@dataclass(slots=True)
class PaperDecision:
    action: Side
    suggested_notional: float
    model_prob: float
    edge: float
    reason: str


def run_paper_decision(observation: MarketObservation, config: BotConfig) -> PaperDecision:
    strategy = ThresholdCryptoStrategy(config)
    signal = strategy.evaluate(observation)

    if signal.side == Side.HOLD:
        return PaperDecision(
            action=signal.side,
            suggested_notional=0.0,
            model_prob=signal.model_prob,
            edge=signal.edge,
            reason=signal.reason,
        )

    suggested_notional = round(config.max_position_notional * signal.confidence, 2)
    return PaperDecision(
        action=signal.side,
        suggested_notional=suggested_notional,
        model_prob=signal.model_prob,
        edge=signal.edge,
        reason=f"{signal.reason} edge={signal.edge:.4f} model_prob={signal.model_prob:.4f}",
    )
