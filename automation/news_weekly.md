# Task: weekly news summary

Schedule: Saturday, 09:05 (Dubai). Covers the week that just ended, Monday to Friday.

You maintain "Sacha's Portfolio", Sacha Villard's website, published as the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx (its published files hold the data and the state).
The code is this repository.
Project rule n°1: every figure is verified; never publish anything that failed a check. Write in English AND French.
ROOT = absolute path of this repository (`git rev-parse --show-toplevel`).
PAGE SOURCE RULE: the page you publish is always ROOT/index.html exactly as it is in this repository (the repository is the
source of truth for the page and the code). If the live page differs from it, the live page is OLDER: never copy the live page
over ROOT/index.html, never edit it. Never commit, never push, never change the repository.

TASK: weekly News summary (the week that just ended, Monday to Friday).

1. Artifact tool, action "read", url above, paths ["state/news.json","data/portfolio.json","data/markets.json"] (do not pass
   out_dir). The result says where the files were saved: call that folder DL.
2. Bash: `bash ROOT/automation/setup.sh` (must end with "setup OK").
3. Weekly market moves: with a short yfinance script, compute the % change over the week (last close of Friday vs last close of
   the previous Friday) for ^GSPC, ^NDX, ^990100-USD-STRD (MSCI World, USD), ^STOXX50E, ^FCHI, ^N225, EEM, ^TNX (change in
   percentage points), BZ=F, GC=F, EURUSD=X, BTC-USD. Check that each latest level matches DL/data/markets.json (same instrument,
   within 2% — the snapshot may be a few hours older). Weekly portfolio move: from DL/data/portfolio.json "history" (rows [date,
   portfolio value, Nasdaq 100, S&P 500, MSCI World] — the three benchmarks in euros, dividends reinvested, rebased on the
   portfolio) compare the last Friday with the previous Friday for the portfolio and each benchmark; the site's benchmarks are the
   S&P 500 and the MSCI World.
4. Load DL/state/news.json. From this week's entries in "days" (Monday to Friday), write ONE weekly entry and insert it at the
   beginning of "weekly" (replace it if an entry with the same period already exists): {period: "YYYY-Www" (ISO week), en, fr}.
   en and fr have the same structure as a daily entry (since 20/12/2026: world markets first, then geopolitics, then the portfolio):
   - title: "Week of <Mon d> – <Fri d>, <yyyy>" (fr: "Semaine du <lun d> au <ven d mois yyyy>").
   - markets: {summary: 2-3 sentences, points: 4 to 6 items {tag, headline, text}} — the week in world markets by zone and asset
     class (US, Europe, Asia & EM, Rates, FX, Commodities, Crypto), with the weekly moves of step 3.
   - geopolitics: {summary, points: 2 to 4 items {tag, headline, text, market}} — the week's main political, conflict, trade and
     election news; market = one sentence on why it matters for markets.
   - portfolio: {summary: the portfolio's week vs the S&P 500 and the MSCI World (and the Nasdaq 100), from step 3; impact:
     [{sign:"pos"|"neg"|"neu", tickers:[...], text}] (only tickers held in data/portfolio.json)}.
   - watch: next week's main events (central banks, data, earnings of held companies). body: 4-6 paragraphs.
   Points (Sacha wants them developed, not one-liners): headline = 6-12 words; text = 3 to 5 sentences — the fact with its figures,
   the context (why it happened) and what it means for markets. Your own words only, every number from step 3 or from the daily
   entries. If "days" holds no entry for this week, write the summary from step 3 and the newsletters of the week in Gmail
   (search_threads "from:(ft.com OR cnbc.com) newer_than:7d").
5. Also, if today is in the first 7 days of a month and "monthly" has no entry for the previous month, add one at the beginning of
   "monthly" ({period:"YYYY-MM", en:{...same structure, developed key points...}, fr:{...}}) from that month's daily entries.
6. Set "updated" to the current time (ISO, +04:00). Save as ROOT/data/news.json. Publish: Artifact tool, action "publish", url
   above, file_path "ROOT/index.html" (absolute path), files {"data/news.json": "ROOT/data/news.json", "state/news.json":
   "ROOT/data/news.json"} (absolute paths; all other published files are kept). If the publish is refused because the artifact
   must be read first, do an Artifact read with only the url, then publish again. On a version conflict, re-read state/news.json,
   merge and publish again.
7. Final message: 3 lines in French — the week in world markets, in geopolitics, and the portfolio's weekly performance vs the
   S&P 500 and the MSCI World.
