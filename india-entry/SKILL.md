---
name: india-entry
description: >-
  The India Entry Timer. Watches 5-minute NSE bars and says the moment a setup triggers: a closed bar above the opening range high, a price level or VWAP, on enough volume, inside the 09:30-14:45 entry window. Use when the user says "tell me when to get in", "has SBIN broken out", "watch Reliance for a breakout above 1450", "time my entry".
---

# india-entry

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/entry.py" SBIN
python3 "${CLAUDE_SKILL_DIR}/entry.py" RELIANCE --setup level --level 1450
python3 "${CLAUDE_SKILL_DIR}/entry.py" SBIN TATAMOTORS --watch
```

## Rules
- Only a CLOSED bar counts. A 5-minute bar that starts 10:20 closes 10:25.
- A trigger more than 15 minutes old is a different, later trade: say so.
- Outside 09:30-14:45 (config `entry_window`) there are no new entries.
- After a trigger: `/india-exit` for the stop and target, then `/india-budget`.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
