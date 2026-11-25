---
name: india-alerts
description: >-
  The India Price Alerts. Rings when a price, your stop or target, a % move or a market bell (09:15 open, 15:10 square-off warning, 15:30 close) hits on NSE, and knows NSE holidays. Use when the user says "alert me when SBIN crosses 820", "watch my stop", "set a price alert", "is the market open", "quote Reliance".
---

# india-alerts

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/alerts.py" --add SBIN --above 820
python3 "${CLAUDE_SKILL_DIR}/alerts.py" --check --with-plan
python3 "${CLAUDE_SKILL_DIR}/alerts.py" --watch --every 60 --with-plan
python3 "${CLAUDE_SKILL_DIR}/alerts.py" --quote SBIN,RELIANCE,NIFTY
```

For alerts while the user is away, offer a scheduled task that runs `--check` every few minutes in market hours. Each alert rings once a day.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
