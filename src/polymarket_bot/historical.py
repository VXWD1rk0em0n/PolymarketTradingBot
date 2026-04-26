from __future__ import annotations

import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .polymarket import PolymarketClient


def _date_range(start_date: date, end_date: date) -> list[date]:
    current = start_date
    dates: list[date] = []
    while current <= end_date:
        dates.append(current)
        current += timedelta(days=1)
    return dates


def fetch_daily_reference_prices(client: PolymarketClient, product_id: str, start_date: date, end_date: date) -> dict[str, float]:
    prices: dict[str, float] = {}
    for day in _date_range(start_date, end_date):
        prices[day.isoformat()] = client.fetch_reference_price(product_id=product_id, on_date=day.isoformat())
    return prices


def fetch_market_history_csv(
    client: PolymarketClient,
    market_id: str,
    reference_pair: str,
    start_date: date,
    end_date: date,
    output_path: str | Path,
) -> Path:
    market = client.fetch_market(market_id, reference_price=client.fetch_reference_price(reference_pair))
    if not market.yes_token_id:
        raise ValueError("Market is missing a YES token id, cannot fetch price history.")

    history = client.fetch_price_history(
        token_id=market.yes_token_id,
        start_ts=datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc),
        end_ts=datetime.combine(end_date + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc),
        fidelity=1440,
        interval="1d",
    )
    reference_prices = fetch_daily_reference_prices(client, reference_pair, start_date, end_date)

    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["timestamp", "reference_price", "threshold_price", "market_prob", "question", "end_date"])
        for point in history:
            observed_at = datetime.fromtimestamp(int(point["t"]), tz=timezone.utc)
            day_key = observed_at.date().isoformat()
            reference_price = reference_prices.get(day_key)
            if reference_price is None:
                continue
            writer.writerow(
                [
                    observed_at.isoformat().replace("+00:00", "Z"),
                    reference_price,
                    market.threshold_price,
                    point["p"],
                    market.question,
                    market.end_date.isoformat().replace("+00:00", "Z") if market.end_date else "",
                ]
            )
    return output
