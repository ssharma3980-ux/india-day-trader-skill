---
name: india-broker
description: >-
  The India Order Executor for Upstox. Paper trading by default; sandbox or live Upstox only with an explicit flag, an access token in the environment, a pass from /india-risk, and the user typing the exact confirmation ("YES BUY 25 SBIN") for that order. Places the SL-M stop after the fill with its own confirmation. Use when the user says "place the order", "buy it", "send to Upstox", "paper trade this", "show my positions".
---

# india-broker

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --list
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --send 0                       # paper
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --send 0 --live                # shows the ticket and the words to type
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --send 0 --live --confirm "YES BUY 25 SBIN"
python3 "${CLAUDE_SKILL_DIR}/ticket.py" --stop-for 0 --live --confirm "YES STOP 25 SBIN"
```

Upstox setup: create an app at the Upstox developer console, log in each morning (tokens expire about 03:30 IST), and set `UPSTOX_ACCESS_TOKEN` in the environment. Never ask the user to paste a token into chat.

## Hard rules
- Never send a live or sandbox order without the user's own typed confirmation in this conversation, for that exact order. Do not type it for them, and do not reuse an earlier yes.
- Never send an order /india-risk did not pass.
- Paper is the default. Say clearly which mode was used.
- If the stop could not be placed, tell the user to place it in the Upstox app immediately.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
