---
name: india-budget
description: >-
  The India Budget Manager. Sizes each position to your capital and max loss per trade, capped by intraday (MIS) leverage and a per-stock limit, and shows full Indian charges (Upstox brokerage, STT, exchange, SEBI, stamp duty, GST), the breakeven move and the real loss at the stop. Use when the user says "how many shares", "size this trade", "what will it cost", "brokerage and charges".
---

# india-budget

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/size.py" --from-plan SBIN --save
python3 "${CLAUDE_SKILL_DIR}/size.py" RELIANCE --entry 1450 --stop 1438 --capital 50000 --risk 500
```

Set `capital`, `risk_per_trade_pct`, `leverage` (5 is typical for MIS on large caps; your broker's margin page is the truth) in trader/config.json.

## Rules
- Quantity comes from the stop distance, never from "how much I want to make".
- Warn when charges eat more than 20% of the planned loss: the trade is too small.
- `--save` adds the order to trader/orders.json for /india-risk.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
