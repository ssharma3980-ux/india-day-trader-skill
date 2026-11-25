---
name: india-insider
description: >-
  The India Insider and Big-Money Tracker, the Indian answer to a Pelosi tracker. Reads SEBI insider-trading (PIT) disclosures on NSE, where promoters, directors and key staff report buying or selling their own company's shares, plus NSE bulk and block deals and promoter pledges. Use when the user says "are promoters buying", "insider trades", "bulk deals today", "who bought SBIN", "pledge", "smart money".
---

# india-insider

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/insider.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/insider.py" --insider --days 7 --min-value 1
python3 "${CLAUDE_SKILL_DIR}/insider.py" SBIN TATAMOTORS --insider --days 90
python3 "${CLAUDE_SKILL_DIR}/insider.py" --bulk --block
```

India does not publish politicians' stock trades, so there is no Pelosi equivalent; this tracks what is disclosed.

## Rules
- Separate open-market buys from ESOP allotments, gifts, transfers and pledges (the `mode` field).
- Disclosures arrive up to 2 trading days late. Information, not a signal to copy.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
