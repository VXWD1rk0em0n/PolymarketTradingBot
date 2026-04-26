# Polymarket Trading Bot

This project scaffolds a research and execution workflow for Polymarket-style crypto prediction markets.

It includes:

- A reusable strategy interface
- CSV-based backtesting
- Paper/live-test execution loop
- A Polymarket Gamma/CLOB read-only client scaffold
- Historical CSV generation from live Polymarket plus Coinbase reference prices
- SQLite state tracking for decisions and orders
- Risk checks for liquidity, spread, expiry, and exposure
- A live order execution wrapper around Polymarket's official Python SDK
- Example sample data for strategy iteration

## Strategy model

The included strategy is a simple probability edge model intended for crypto threshold markets, such as:

- "Will BTC finish above X by date Y?"
- "Will ETH trade above X this week?"

The strategy compares:

- `market_prob`: the current Polymarket implied probability for `YES`
- `model_prob`: a model-derived probability from a reference crypto price, threshold, volatility, and time to expiry

When the model probability is sufficiently above market probability, it signals `BUY_YES`.
When the model probability is sufficiently below market probability, it signals `BUY_NO`.
Otherwise it holds.

The parser now supports payloads closer to Polymarket's public docs:

- Gamma API market metadata from `https://gamma-api.polymarket.com`
- CLOB midpoint pricing from `https://clob.polymarket.com`
- Market snapshots that include `question`, `outcomes`, `outcomePrices`, `endDate`, and a separate `reference_price`

## Project layout

```text
PolymarketTradingBot/
  pyproject.toml
  .env.example
  sample_data/
    btc_threshold_sample.csv
  src/
    polymarket_bot/
      __init__.py
      backtest.py
      cli.py
      config.py
      data.py
      models.py
      paper.py
      polymarket.py
      strategy.py
```

## Install

Use Python 3.11+.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -e .
```

For live trading support:

```powershell
py -m pip install -e .[live]
```

## Backtest

```powershell
py -m polymarket_bot.cli backtest --csv sample_data/btc_threshold_sample.csv
```

## Paper/live-test loop

Dry-run against a JSON market snapshot:

```powershell
py -m polymarket_bot.cli paper --market-file sample_data/market_snapshot.json
```

API-based polling:

```powershell
py -m polymarket_bot.cli paper --market-id bitcoin-above-66k-on-april-26 --reference-pair BTC-USD
```

Create a real snapshot file from a live Polymarket market plus a live reference price:

```powershell
py -m polymarket_bot.cli snapshot --market-id bitcoin-above-66k-on-april-26 --reference-pair BTC-USD --out sample_data/market_snapshot.json
```

Create a historical CSV for backtesting from live public APIs:

```powershell
py -m polymarket_bot.cli history --market-id bitcoin-above-66k-on-april-26 --start-date 2026-04-19 --end-date 2026-04-25 --reference-pair BTC-USD --out sample_data/btc_66k_history.csv
```

Initialize the local state database:

```powershell
py -m polymarket_bot.cli db-init
```

Evaluate one market and record the decision:

```powershell
py -m polymarket_bot.cli trade --market-id bitcoin-above-66k-on-april-26 --reference-pair BTC-USD
```

Attempt a live order only after credentials and `ALLOW_LIVE_ORDERS=true` are configured:

```powershell
py -m polymarket_bot.cli trade --market-id bitcoin-above-66k-on-april-26 --reference-pair BTC-USD --live
```

Derive Polymarket API credentials from your private key:

```powershell
py -m polymarket_bot.cli auth derive-creds
```

## Environment

Copy `.env.example` and populate values if you want API-backed runs.

Supported environment variables:

- `POLYMARKET_GAMMA_API_URL`
- `POLYMARKET_CLOB_API_URL`
- `PAPER_STARTING_CASH`
- `MAX_POSITION_NOTIONAL`
- `MAX_OPEN_EXPOSURE`
- `MAX_DAILY_LOSS`
- `MIN_LIQUIDITY`
- `MAX_SPREAD`
- `MIN_HOURS_TO_EXPIRY`
- `EDGE_THRESHOLD`
- `MODEL_VOLATILITY`
- `FEE_BUFFER_BPS`
- `BOT_DB_PATH`
- `POLYMARKET_CHAIN_ID`
- `POLYMARKET_PRIVATE_KEY`
- `POLYMARKET_FUNDER_ADDRESS`
- `POLYMARKET_API_KEY`
- `POLYMARKET_API_SECRET`
- `POLYMARKET_API_PASSPHRASE`
- `POLYMARKET_SIGNATURE_TYPE`
- `ALLOW_LIVE_ORDERS`

Live orders are blocked by default. The project only submits a real order if:

- the official Polymarket SDK is installed
- trading credentials are configured
- `ALLOW_LIVE_ORDERS=true`
- the `trade` command is called with `--live`

## Notes

- This is not financial advice.
- Polymarket markets are event contracts, not spot crypto. Strategy quality depends heavily on the market specification and expiry handling.
- Before trading real funds, validate fees, slippage, liquidity, market resolution rules, and API semantics.
- Polymarket's docs recommend using the official SDK for authentication and order submission instead of hand-rolling signed requests.
