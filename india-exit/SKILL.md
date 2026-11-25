---
name: india-exit
description: >-
  The India Exit Planner. Sets the stop and target before entry: opening-range low, percent, ATR or your own price, rounded to the NSE 0.05 tick, target as an R multiple, plus a hard time exit before the intraday square-off. Use when the user says "where should my stop be", "set a target", "plan the exit", "what's my risk on this trade".
---

# india-exit

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/exit.py" SBIN --entry 812.40 --stop range --save
python3 "${CLAUDE_SKILL_DIR}/exit.py" RELIANCE --entry 1450 --stop pct --stop-param 0.8 --target 2 --save
```

`--save` writes trader/plan.json, which /india-budget, /india-timemachine and /india-alerts read.

## Rules
- The stop is decided before entry and never moved further away.
- Intraday (MIS) positions are squared off by the broker near 15:15-15:20; the plan exits by 15:10 (config `squareoff`).
- A stop does not protect against a gap or an upper/lower circuit. Say it when results or news are due.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
