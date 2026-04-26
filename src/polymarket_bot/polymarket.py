from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from .config import BotConfig
from .models import MarketObservation


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _parse_float(value: object, default: float | None = None) -> float | None:
    if value in (None, ""):
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        return float(stripped)
    return default


def _parse_json_list(value: object) -> list[object]:
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return parsed if isinstance(parsed, list) else []
    return []


def _extract_threshold_from_question(question: str) -> float | None:
    patterns = [
        r"above \$?([0-9][0-9,]*(?:\.[0-9]+)?)",
        r"over \$?([0-9][0-9,]*(?:\.[0-9]+)?)",
        r"reach(?:es)? \$?([0-9][0-9,]*(?:\.[0-9]+)?)",
        r"exceed(?:s)? \$?([0-9][0-9,]*(?:\.[0-9]+)?)",
    ]
    lowered = question.lower()
    for pattern in patterns:
        match = re.search(pattern, lowered)
        if match:
            return float(match.group(1).replace(",", ""))
    return None


def _extract_token_ids(payload: dict[str, object]) -> tuple[str, str]:
    direct_yes = str(payload.get("yes_token_id", "") or payload.get("yesTokenId", "") or "")
    direct_no = str(payload.get("no_token_id", "") or payload.get("noTokenId", "") or "")
    if direct_yes or direct_no:
        return direct_yes, direct_no

    tokens = payload.get("tokens")
    if isinstance(tokens, list):
        yes_token = ""
        no_token = ""
        for token in tokens:
            if not isinstance(token, dict):
                continue
            outcome = str(token.get("outcome", "")).strip().lower()
            token_id = str(token.get("token_id", "") or token.get("tokenId", "") or token.get("id", "") or "")
            if outcome == "yes" and token_id:
                yes_token = token_id
            elif outcome == "no" and token_id:
                no_token = token_id
        if yes_token or no_token:
            return yes_token, no_token

    clob_ids = _parse_json_list(payload.get("clobTokenIds"))
    if len(clob_ids) >= 2:
        return str(clob_ids[0]), str(clob_ids[1])

    return "", ""


def _extract_market_prob(payload: dict[str, object], yes_token_id: str) -> float | None:
    direct = _parse_float(payload.get("market_prob"))
    if direct is not None:
        return direct

    outcomes = [str(item).strip().lower() for item in _parse_json_list(payload.get("outcomes"))]
    prices = _parse_json_list(payload.get("outcomePrices"))
    if outcomes and prices and len(outcomes) == len(prices):
        for outcome, price in zip(outcomes, prices):
            if outcome == "yes":
                parsed = _parse_float(price)
                if parsed is not None:
                    return parsed

    last_trade = _parse_float(payload.get("lastTradePrice"))
    if last_trade is not None and yes_token_id:
        return last_trade

    return None


def normalize_market_payload(payload: dict[str, object], observed_at: datetime) -> MarketObservation:
    question = str(payload.get("question", "") or payload.get("title", "") or "")
    yes_token_id, no_token_id = _extract_token_ids(payload)

    threshold_price = (
        _parse_float(payload.get("threshold_price"))
        or _parse_float(payload.get("strike_price"))
        or _parse_float(payload.get("upperBound"))
        or _parse_float(payload.get("lowerBound"))
        or _extract_threshold_from_question(question)
    )
    if threshold_price is None:
        raise ValueError("Could not derive threshold_price from payload.")

    reference_price = (
        _parse_float(payload.get("reference_price"))
        or _parse_float(payload.get("referencePrice"))
        or _parse_float(payload.get("spot_price"))
        or _parse_float(payload.get("spotPrice"))
        or _parse_float(payload.get("index_price"))
        or _parse_float(payload.get("indexPrice"))
    )
    if reference_price is None:
        raise ValueError("Payload must include a reference_price or equivalent spot price field.")

    market_prob = _extract_market_prob(payload, yes_token_id)
    if market_prob is None:
        raise ValueError("Could not derive market_prob from payload.")

    return MarketObservation(
        timestamp=observed_at,
        market_id=str(payload.get("id", "") or payload.get("market_id", "") or ""),
        slug=str(payload.get("slug", "") or ""),
        question=question,
        reference_price=reference_price,
        threshold_price=threshold_price,
        market_prob=market_prob,
        end_date=_parse_timestamp(str(payload.get("endDate", "") or payload.get("end_date", "") or "")),
        yes_token_id=yes_token_id,
        no_token_id=no_token_id,
        fee_rate_bps=_parse_float(payload.get("fee"), 0.0) or 0.0,
        best_bid=_parse_float(payload.get("bestBid")),
        best_ask=_parse_float(payload.get("bestAsk")),
        liquidity=_parse_float(payload.get("liquidity")),
        volume_24hr=_parse_float(payload.get("volume24hr")),
        neg_risk=bool(payload.get("negRisk", False)),
    )


class PolymarketClient:
    """Read-only market adapter around Gamma and CLOB endpoints.

    Gamma is used for market discovery and metadata.
    CLOB is used for executable prices such as midpoint/best bid-ask.
    """

    def __init__(self, config: BotConfig) -> None:
        self.config = config

    def load_market_from_file(self, path: str | Path) -> MarketObservation:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return normalize_market_payload(payload, observed_at=datetime.now(timezone.utc))

    def _fetch_json(self, url: str) -> object:
        request = Request(
            url,
            headers={
                "User-Agent": "PolymarketTradingBot/0.1 (+https://github.com/VXWD1rk0em0n/CyberScanner)",
                "Accept": "application/json",
            },
        )
        with urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def _fetch_midpoint(self, token_id: str) -> float | None:
        if not token_id:
            return None
        url = f"{self.config.clob_api_url.rstrip('/')}/midpoint?token_id={quote(token_id)}"
        payload = self._fetch_json(url)
        if not isinstance(payload, dict):
            raise ValueError("Unexpected midpoint payload shape.")
        return _parse_float(payload.get("mid_price"))

    def fetch_reference_price(self, product_id: str = "BTC-USD", on_date: str | None = None) -> float:
        url = f"https://api.coinbase.com/v2/prices/{quote(product_id)}/spot"
        if on_date:
            url = f"{url}?date={quote(on_date)}"
        payload = self._fetch_json(url)
        if not isinstance(payload, dict):
            raise ValueError("Unexpected Coinbase spot price payload shape.")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise ValueError("Coinbase spot price payload missing data object.")
        amount = _parse_float(data.get("amount"))
        if amount is None:
            raise ValueError("Coinbase spot price payload missing amount.")
        return amount

    def fetch_market_payload(self, market_id: str) -> dict[str, object]:
        if market_id.isdigit():
            url = f"{self.config.gamma_api_url.rstrip('/')}/markets/{market_id}"
        else:
            url = f"{self.config.gamma_api_url.rstrip('/')}/markets?slug={quote(market_id)}"
        payload = self._fetch_json(url)
        if isinstance(payload, list):
            if not payload:
                raise ValueError(f"No market found for slug: {market_id}")
            first = payload[0]
            if not isinstance(first, dict):
                raise ValueError("Unexpected market list payload shape.")
            return first
        if not isinstance(payload, dict):
            raise ValueError("Unexpected market payload shape.")
        return payload

    def fetch_market(self, market_id: str, reference_price: float | None = None) -> MarketObservation:
        observed_at = datetime.now(timezone.utc)
        payload = self.fetch_market_payload(market_id)
        if reference_price is not None:
            payload["reference_price"] = reference_price
        normalized = normalize_market_payload(payload, observed_at=observed_at)

        if normalized.yes_token_id:
            midpoint = self._fetch_midpoint(normalized.yes_token_id)
            if midpoint is not None:
                normalized.market_prob = midpoint

        return normalized

    def fetch_executable_price(self, token_id: str, side: str) -> float | None:
        url = f"{self.config.clob_api_url.rstrip('/')}/price?token_id={quote(token_id)}&side={quote(side)}"
        payload = self._fetch_json(url)
        if not isinstance(payload, dict):
            raise ValueError("Unexpected price payload shape.")
        return _parse_float(payload.get("price"))

    def fetch_price_history(
        self,
        token_id: str,
        start_ts: datetime,
        end_ts: datetime,
        interval: str = "1d",
        fidelity: int = 1440,
    ) -> list[dict[str, float]]:
        url = (
            f"{self.config.clob_api_url.rstrip('/')}/prices-history"
            f"?market={quote(token_id)}"
            f"&startTs={int(start_ts.timestamp())}"
            f"&endTs={int(end_ts.timestamp())}"
            f"&interval={quote(interval)}"
            f"&fidelity={fidelity}"
        )
        payload = self._fetch_json(url)
        if not isinstance(payload, dict):
            raise ValueError("Unexpected prices-history payload shape.")
        history = payload.get("history", [])
        if not isinstance(history, list):
            raise ValueError("Unexpected history field shape.")
        normalized_history: list[dict[str, float]] = []
        for item in history:
            if not isinstance(item, dict):
                continue
            timestamp = _parse_float(item.get("t"))
            price = _parse_float(item.get("p"))
            if timestamp is None or price is None:
                continue
            normalized_history.append({"t": timestamp, "p": price})
        return normalized_history
