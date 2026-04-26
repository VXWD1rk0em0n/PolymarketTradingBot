from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from .backtest import run_backtest
from .config import load_config
from .data import load_backtest_csv
from .execution import TradingExecutor
from .historical import fetch_market_history_csv
from .models import OrderIntent, Side
from .paper import run_paper_decision
from .polymarket import PolymarketClient
from .risk import RiskManager
from .storage import StateStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Polymarket crypto trading bot scaffold")
    subparsers = parser.add_subparsers(dest="command", required=True)

    backtest = subparsers.add_parser("backtest", help="Run a CSV backtest")
    backtest.add_argument("--csv", required=True, help="Path to historical CSV data")

    paper = subparsers.add_parser("paper", help="Run a paper/live-test decision")
    paper.add_argument("--market-file", help="Path to local market snapshot JSON")
    paper.add_argument("--market-id", help="Remote market id to poll from API")
    paper.add_argument("--reference-price", type=float, help="Reference spot price to pair with remote market metadata")
    paper.add_argument(
        "--reference-pair",
        default="BTC-USD",
        help="Coinbase spot pair to use when fetching a remote market without --reference-price",
    )

    snapshot = subparsers.add_parser("snapshot", help="Create a local snapshot from a live Polymarket market")
    snapshot.add_argument("--market-id", required=True, help="Polymarket market id or slug")
    snapshot.add_argument("--out", required=True, help="Output JSON file path")
    snapshot.add_argument("--reference-price", type=float, help="Reference spot price to store in snapshot")
    snapshot.add_argument(
        "--reference-pair",
        default="BTC-USD",
        help="Coinbase spot pair to use when --reference-price is not supplied",
    )

    history = subparsers.add_parser("history", help="Build a historical CSV from live Polymarket and Coinbase data")
    history.add_argument("--market-id", required=True, help="Polymarket market id or slug")
    history.add_argument("--start-date", required=True, help="YYYY-MM-DD")
    history.add_argument("--end-date", required=True, help="YYYY-MM-DD")
    history.add_argument("--out", required=True, help="Output CSV path")
    history.add_argument("--reference-pair", default="BTC-USD", help="Reference pair for Coinbase spot history")

    db = subparsers.add_parser("db-init", help="Initialize the local SQLite state database")

    auth = subparsers.add_parser("auth", help="Authenticated trading utilities")
    auth_subparsers = auth.add_subparsers(dest="auth_command", required=True)
    derive = auth_subparsers.add_parser("derive-creds", help="Create or derive Polymarket API credentials")

    trade = subparsers.add_parser("trade", help="Evaluate one market and optionally submit an order")
    trade.add_argument("--market-id", required=True, help="Polymarket market id or slug")
    trade.add_argument("--reference-pair", default="BTC-USD", help="Reference pair for Coinbase spot")
    trade.add_argument("--live", action="store_true", help="Submit a live order if risk checks pass")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    config = load_config()
    store = StateStore(config.db_path)

    if args.command == "backtest":
        observations = load_backtest_csv(args.csv)
        result = run_backtest(observations, config)
        print(f"trades={len(result.trades)}")
        print(f"total_pnl={result.total_pnl:.2f}")
        print(f"final_cash={result.final_cash:.2f}")
        print(f"win_rate={result.win_rate:.2%}")
        print(f"max_drawdown={result.max_drawdown:.2f}")
        return 0

    if args.command == "db-init":
        store.init()
        summary = store.summarize()
        print(f"db_path={config.db_path}")
        print(f"observations={summary['observations']}")
        print(f"decisions={summary['decisions']}")
        print(f"orders={summary['orders']}")
        return 0

    if args.command == "paper":
        store.init()
        client = PolymarketClient(config)
        if args.market_file:
            observation = client.load_market_from_file(Path(args.market_file))
        elif args.market_id:
            reference_price = args.reference_price
            if reference_price is None:
                reference_price = client.fetch_reference_price(args.reference_pair)
            observation = client.fetch_market(args.market_id, reference_price=reference_price)
        else:
            parser.error("paper requires --market-file or --market-id")

        decision = run_paper_decision(observation, config)
        store.record_observation(observation)
        print(f"action={decision.action.value}")
        print(f"suggested_notional={decision.suggested_notional:.2f}")
        print(f"market_prob={observation.market_prob:.4f}")
        print(f"reference_price={observation.reference_price:.2f}")
        print(f"threshold_price={observation.threshold_price:.2f}")
        print(f"reason={decision.reason}")
        return 0

    if args.command == "snapshot":
        client = PolymarketClient(config)
        payload = client.fetch_market_payload(args.market_id)
        reference_price = args.reference_price
        if reference_price is None:
            reference_price = client.fetch_reference_price(args.reference_pair)

        payload["reference_price"] = reference_price
        payload["reference_price_pair"] = args.reference_pair
        payload["reference_price_source"] = "Coinbase spot price API"

        output_path = Path(args.out)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"snapshot_written={output_path}")
        print(f"reference_price={reference_price:.2f}")
        return 0

    if args.command == "history":
        client = PolymarketClient(config)
        output = fetch_market_history_csv(
            client=client,
            market_id=args.market_id,
            reference_pair=args.reference_pair,
            start_date=date.fromisoformat(args.start_date),
            end_date=date.fromisoformat(args.end_date),
            output_path=args.out,
        )
        print(f"history_written={output}")
        return 0

    if args.command == "auth":
        executor = TradingExecutor(config)
        if args.auth_command == "derive-creds":
            creds = executor.derive_api_creds()
            print(json.dumps(creds, indent=2))
            return 0
        parser.error(f"unsupported auth command: {args.auth_command}")

    if args.command == "trade":
        store.init()
        client = PolymarketClient(config)
        observation = client.fetch_market(args.market_id, reference_price=client.fetch_reference_price(args.reference_pair))
        decision = run_paper_decision(observation, config)
        risk = RiskManager(config, store).assess(observation, decision.action, decision.suggested_notional)
        store.record_observation(observation)
        store.record_decision(
            observation.market_id,
            observation.slug,
            decision.action.value,
            decision.suggested_notional,
            risk.allowed,
            risk.reason,
        )

        print(f"action={decision.action.value}")
        print(f"suggested_notional={decision.suggested_notional:.2f}")
        print(f"risk_allowed={str(risk.allowed).lower()}")
        print(f"risk_reason={risk.reason}")
        if not risk.allowed:
            return 0

        if decision.action == Side.BUY_YES:
            token_id = observation.yes_token_id
        elif decision.action == Side.BUY_NO:
            token_id = observation.no_token_id
        else:
            return 0

        if not token_id:
            print("execution_status=blocked")
            print("execution_reason=Required token id is missing from market payload.")
            return 0

        execution_price = client.fetch_executable_price(token_id, "SELL")
        if execution_price is None or execution_price <= 0:
            print("execution_status=blocked")
            print("execution_reason=Unable to determine executable ask price.")
            return 0

        size = round(risk.capped_notional / execution_price, 4)
        intent = OrderIntent(
            market_id=observation.market_id,
            market_slug=observation.slug,
            action=decision.action,
            token_id=token_id,
            notional=risk.capped_notional,
            price=execution_price,
            size=size,
            order_type="GTC",
            live=args.live,
        )
        result = TradingExecutor(config).submit_order(intent)
        store.record_order(intent, result)
        print(f"execution_status={result.status}")
        print(f"execution_price={execution_price:.4f}")
        print(f"execution_size={size:.4f}")
        print(f"live={str(args.live).lower()}")
        print(f"message={result.message}")
        return 0

    parser.error(f"unsupported command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
