---
name: india-risk
description: >-
  The India Risk Manager. Checks every planned order against your limits (loss per trade, daily loss, open positions, trades per day, position size, entry cut-off times, reward:risk, market open, NSE holidays) and blocks anything over them, counting full Indian charges. Use when the user says "check my risk", "can I take this trade", "am I over my limits", or before any order.
---

# india-risk

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/check.py"
python3 "${CLAUDE_SKILL_DIR}/check.py" --pnl -1200
```

Limits live in trader/config.json under `limits` (defaults in the script header). /india-broker refuses any order not marked `pass`.

## Rules
- Blocked means blocked. Do not raise a limit to let a trade through; change the plan or skip it.
- After the daily loss limit is hit, trading is over for the day. Say it kindly and firmly.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
