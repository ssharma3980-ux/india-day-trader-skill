---
name: india-timemachine
description: >-
  The India Time Machine. Before you risk a rupee, replays the rest of the session 10,000 times from the stock's own recent 5-minute NSE bars and checks every past day the opening-range breakout fired, then gives the honest odds of target vs stop vs time exit, net of Indian charges. Use when the user says "what are the odds", "backtest this", "replay this trade", "is this worth taking".
---

# india-timemachine

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" SBIN --from-plan --qty 79
python3 "${CLAUDE_SKILL_DIR}/timemachine.py" RELIANCE --entry 1450 --stop 1438 --target 1474 --at 10:35
```

## Steps
1. Run it with the plan from /india-exit.
2. Report: % target first, % stop first, % time exit, expected value after charges, and the history line.
3. Compare the win rate with the breakeven rate it prints. Say plainly when the odds are against the trade.
4. Never present it as a forecast: about 60 sessions, and results/news days do not repeat.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
