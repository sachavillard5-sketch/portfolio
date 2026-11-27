# Task: weekly news summary

Schedule: Saturday, 09:05 (Dubai). Covers the week that just ended, Monday to Friday.

You maintain "Sacha's Portfolio", Sacha Villard's website, published as the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx (its published files hold the data and the state) and copied to Netlify,
Sacha's public address https://sacha-villard-portfolio.netlify.app (step 6b). The code is this repository.
Project rule n°1: every figure is verified; never publish anything that failed a check. Write in English AND French.
ROOT = absolute path of this repository (`git rev-parse --show-toplevel`).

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
   beginning of "weekly" (replace it if an entry with the same period already exists): {period: "YYYY-Www" (ISO week), en: {title:
   "Week of <Mon d> – <Fri d>, <yyyy>", key_points: 3 to 5 items {tag, headline, text}, impact: [{sign:"pos"|"neg"|"neu",
   tickers:[...], text}] (only tickers held in data/portfolio.json), watch: next week's main events (central banks, data, earnings
   of held companies), body: 4-6 paragraphs including the weekly market moves and the portfolio's weekly performance vs the S&P 500
   and the MSCI World (and the Nasdaq 100)}, fr: {same, in French}}. Key points (Sacha wants them developed, not one-liners): tag =
   one word; headline = 6-12 words; text = 3 to 5 sentences — the fact with its figures, the context (why it happened), what it
   means for markets, and the read-across for the portfolio when relevant; one of them is the portfolio's week vs the S&P 500 and
   the MSCI World. Your own words only, every number from step 3 or from the daily entries. If "days" holds no entry for this
   week, write the summary from step 3 and the newsletters of the week in Gmail (search_threads "from:(ft.com OR cnbc.com)
   newer_than:7d").
5. Also, if today is in the first 7 days of a month and "monthly" has no entry for the previous month, add one at the beginning of
   "monthly" ({period:"YYYY-MM", en:{...same structure, developed key points...}, fr:{...}}) from that month's daily entries.
6. Set "updated" to the current time (ISO, +04:00). Save as ROOT/data/news.json. Publish: Artifact tool, action "publish", url
   above, file_path "ROOT/index.html" (absolute path), files {"data/news.json": "ROOT/data/news.json", "state/news.json":
   "ROOT/data/news.json"} (absolute paths; all other published files are kept). If the publish is refused because the artifact
   must be read first, do an Artifact read with only the url, then publish again. On a version conflict, re-read state/news.json,
   merge and publish again.
6b. Copy the update to Netlify, only after step 6 succeeded (only news.json changes; the rest of the Netlify site is kept):
   `cd ROOT/pipeline && NETLIFY_TOKEN=proxy-injected DEPLOY_TITLE="Weekly news summary" python3 netlify_deploy.py fd54d8a5-747e-4a54-be2c-6d1954a39536 ../index.html data/news.json=ROOT/data/news.json`
   The real Netlify key is added by the network proxy of the "portfolio" environment: never ask for it, never write a key anywhere.
   It must print a line starting with "Netlify OK" or "Netlify : rien à envoyer". If it fails, retry once; if it still fails, do
   not block (the claude.ai site is already published) and mention it in the final message.
7. Final message: 3 lines in French — the week in three points, with the portfolio's weekly performance vs the S&P 500 and the
   MSCI World — plus one line with the Netlify result (OK / skipped / error).
