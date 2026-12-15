# Trader skills

The `trader-*` folders are Claude Code skills from
https://github.com/Jakeschincariol/day-trader-skill (commit 3d0f4ef),
MIT-licensed; see `LICENSE-day-trader-skill`.

Claude Code loads them automatically in any session opened in this repo.

Notes:
- `trader-broker` can send orders to Interactive Brokers. It defaults to paper
  trading and asks for confirmation before each order.
- `trader-analyst` and `trader-news` call SEC EDGAR, which requires a contact
  string in the `SEC_USER_AGENT` environment variable.
- The skills fetch data from Yahoo Finance, SEC, Stooq, Nasdaq Trader, NYSE and
  the House/Senate disclosure sites, so those hosts must be reachable.
