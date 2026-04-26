from __future__ import annotations

from dataclasses import asdict

from .config import BotConfig
from .models import ExecutionResult, OrderIntent

try:
    from py_clob_client.client import ClobClient as AuthenticatedClobClient
    from py_clob_client.clob_types import ApiCreds
except ImportError:  # pragma: no cover
    AuthenticatedClobClient = None
    ApiCreds = None


class TradingExecutor:
    def __init__(self, config: BotConfig) -> None:
        self.config = config

    def _require_sdk(self) -> None:
        if AuthenticatedClobClient is None or ApiCreds is None:
            raise RuntimeError(
                "Live trading requires the official package `py-clob-client-v2`. Install with `pip install -e .[live]`."
            )

    def derive_api_creds(self) -> dict[str, str]:
        self._require_sdk()
        if not self.config.private_key:
            raise RuntimeError("POLYMARKET_PRIVATE_KEY must be set to derive API credentials.")
        client = AuthenticatedClobClient(
            host=self.config.clob_api_url,
            chain=self.config.chain_id,
            key=self.config.private_key,
        )
        creds = client.create_or_derive_api_creds()
        return dict(creds)

    def _build_client(self):
        self._require_sdk()
        if not self.config.private_key:
            raise RuntimeError("POLYMARKET_PRIVATE_KEY is required for live trading.")
        if not all([self.config.api_key, self.config.api_secret, self.config.api_passphrase]):
            raise RuntimeError("POLYMARKET_API_KEY, POLYMARKET_API_SECRET, and POLYMARKET_API_PASSPHRASE are required.")
        creds = ApiCreds(
            api_key=self.config.api_key,
            api_secret=self.config.api_secret,
            api_passphrase=self.config.api_passphrase,
        )
        return AuthenticatedClobClient(
            host=self.config.clob_api_url,
            chain=self.config.chain_id,
            key=self.config.private_key,
            creds=creds,
            signature_type=self.config.signature_type,
            funder=self.config.funder_address or None,
        )

    def submit_order(self, intent: OrderIntent) -> ExecutionResult:
        if not intent.live:
            return ExecutionResult(submitted=False, status="paper_recorded", message="Paper mode only. No live order sent.")
        if not self.config.allow_live_orders:
            return ExecutionResult(
                submitted=False,
                status="blocked",
                message="ALLOW_LIVE_ORDERS is not enabled. Refusing to send a live order.",
            )

        client = self._build_client()
        response = client.create_and_post_order(
            {
                "token_id": intent.token_id,
                "price": intent.price,
                "size": intent.size,
                "side": "BUY",
            },
            {"tick_size": "0.01", "neg_risk": False},
        )
        payload = asdict(response) if hasattr(response, "__dataclass_fields__") else dict(response)
        return ExecutionResult(
            submitted=True,
            status=str(payload.get("status", "submitted")),
            order_id=str(payload.get("orderID", "") or payload.get("order_id", "")),
            message=str(payload),
        )
