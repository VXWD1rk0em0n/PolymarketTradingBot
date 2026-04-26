from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


@dataclass(slots=True)
class BotConfig:
    gamma_api_url: str = "https://gamma-api.polymarket.com"
    clob_api_url: str = "https://clob.polymarket.com"
    paper_starting_cash: float = 1000.0
    max_position_notional: float = 100.0
    max_open_exposure: float = 300.0
    max_daily_loss: float = 150.0
    min_liquidity: float = 5000.0
    max_spread: float = 0.04
    min_hours_to_expiry: float = 6.0
    edge_threshold: float = 0.08
    model_volatility: float = 0.18
    fee_buffer_bps: float = 75.0
    db_path: str = "bot_state.sqlite3"
    chain_id: int = 137
    signature_type: int = 1
    private_key: str = ""
    funder_address: str = ""
    api_key: str = ""
    api_secret: str = ""
    api_passphrase: str = ""
    allow_live_orders: bool = False


def load_config() -> BotConfig:
    _load_dotenv()
    return BotConfig(
        gamma_api_url=os.getenv("POLYMARKET_GAMMA_API_URL", "https://gamma-api.polymarket.com"),
        clob_api_url=os.getenv("POLYMARKET_CLOB_API_URL", "https://clob.polymarket.com"),
        paper_starting_cash=float(os.getenv("PAPER_STARTING_CASH", "1000")),
        max_position_notional=float(os.getenv("MAX_POSITION_NOTIONAL", "100")),
        max_open_exposure=float(os.getenv("MAX_OPEN_EXPOSURE", "300")),
        max_daily_loss=float(os.getenv("MAX_DAILY_LOSS", "150")),
        min_liquidity=float(os.getenv("MIN_LIQUIDITY", "5000")),
        max_spread=float(os.getenv("MAX_SPREAD", "0.04")),
        min_hours_to_expiry=float(os.getenv("MIN_HOURS_TO_EXPIRY", "6")),
        edge_threshold=float(os.getenv("EDGE_THRESHOLD", "0.08")),
        model_volatility=float(os.getenv("MODEL_VOLATILITY", "0.18")),
        fee_buffer_bps=float(os.getenv("FEE_BUFFER_BPS", "75")),
        db_path=os.getenv("BOT_DB_PATH", "bot_state.sqlite3"),
        chain_id=int(os.getenv("POLYMARKET_CHAIN_ID", "137")),
        signature_type=int(os.getenv("POLYMARKET_SIGNATURE_TYPE", "1")),
        private_key=os.getenv("POLYMARKET_PRIVATE_KEY", ""),
        funder_address=os.getenv("POLYMARKET_FUNDER_ADDRESS", ""),
        api_key=os.getenv("POLYMARKET_API_KEY", ""),
        api_secret=os.getenv("POLYMARKET_API_SECRET", ""),
        api_passphrase=os.getenv("POLYMARKET_API_PASSPHRASE", ""),
        allow_live_orders=os.getenv("ALLOW_LIVE_ORDERS", "false").lower() in {"1", "true", "yes", "on"},
    )
