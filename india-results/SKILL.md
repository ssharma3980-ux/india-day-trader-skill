---
name: india-results
description: >-
  The India Results Analyst. Reads the quarterly results a company filed with NSE (XBRL under SEBI LODR) and sums up what changed: revenue from operations, net profit, EPS and margins, each against the same quarter a year earlier, standalone or consolidated, and finds the next results date from NSE board meetings. Use when the user says "how were SBIN's results", "Q2 numbers for Reliance", "is profit growing", "when are results".
---

# india-results

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/results.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/results.py" SBIN --quarters 6
python3 "${CLAUDE_SKILL_DIR}/results.py" RELIANCE --consolidated
python3 "${CLAUDE_SKILL_DIR}/results.py" TCS --calendar
python3 "${CLAUDE_SKILL_DIR}/results.py" --xbrl downloaded.xml
```

## Rules
- Filed numbers first; say standalone or consolidated (news usually quotes consolidated for groups).
- Growth is against the same quarter a year earlier; many Indian businesses are seasonal.
- Flag when other income is a large part of profit before tax.
- If the user pastes a results PDF or concall transcript, read it and summarise guidance, margins and demand.
- Never call a stock a buy or a sell.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
