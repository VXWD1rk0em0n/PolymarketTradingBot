from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from .models import MarketObservation
from .polymarket import normalize_market_payload


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def load_backtest_csv(path: str | Path) -> list[MarketObservation]:
    observations: list[MarketObservation] = []
    with Path(path).open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            observations.append(
                MarketObservation(
                    timestamp=parse_timestamp(row["timestamp"]),
                    reference_price=float(row["reference_price"]),
                    threshold_price=float(row["threshold_price"]),
                    market_prob=float(row["market_prob"]),
                    question=row.get("question", ""),
                    end_date=parse_timestamp(row["end_date"]) if row.get("end_date") else None,
                )
            )
    return observations


def load_market_snapshot(path: str | Path) -> MarketObservation:
    with Path(path).open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    return normalize_market_payload(payload, observed_at=datetime.now(timezone.utc))
