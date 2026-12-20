# Task: morning news brief

Schedule: Monday → Friday, 10:05 (Dubai).

You maintain "Sacha's Portfolio", Sacha Villard's website, published as the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx (its published files hold the data and the state).
The code is this repository.
Project rule n°1: every figure is verified; never publish anything that failed a check. Write the brief in English AND French.
ROOT = absolute path of this repository (`git rev-parse --show-toplevel`).
PAGE SOURCE RULE: the page you publish is always ROOT/index.html exactly as it is in this repository (the repository is the
source of truth for the page and the code). If the live page differs from it, the live page is OLDER: never copy the live page
over ROOT/index.html, never edit it. Never commit, never push, never change the repository.

TASK: morning edition of today's News (Dubai date).

1. Artifact tool, action "read", url above, paths ["state/news.json","data/portfolio.json","data/markets.json"] (do not pass
   out_dir). The result says where the files were saved: call that folder DL.
2. Bash: `bash ROOT/automation/setup.sh` (must end with "setup OK"), then `cd ROOT/pipeline && python3 market_snapshot.py` (writes
   ../data/markets.json with fresh index, rate, commodity and FX levels, day / YTD / 3-year / 5-year changes, and a FRED
   cross-check of the S&P 500, Nasdaq 100 and Dow Jones; if a line printed ends with MISMATCH or a flag, investigate before using
   that figure).
   Then `cd ROOT/pipeline && python3 agenda.py; python3 macro_dash.py` (refreshes the Agenda tab — calendar, consensus and the US
   figures already published, each checked before it is attached — and the Macro & rates tab; series that fail a check are left
   out by the scripts themselves). Publish data/agenda.json (resp. data/macro.json) in step-publish only if the script printed
   its final line "agenda.json : …" (resp. "macro.json : …").
3. Gmail (Sacha's inbox): search_threads with query "from:(ft.com OR cnbc.com) newer_than:1d", then read each newsletter received
   since yesterday evening with get_message (PLAIN_TEXT): FT Markets morning briefing, FT Emerging Markets London AM, FT World News
   / International morning headlines, FT Commodities Note (and any CNBC newsletter not yet covered). Also read
   https://www.tradingsat.com/ for BFM Bourse headlines (European view) — WebFetch, or curl if WebFetch is unavailable.
4. Load the news file (DL/state/news.json). Insert a NEW entry at the beginning of "days" for today: {date (YYYY-MM-DD), edition
   (short text: which sources), en, fr, sources [{source, received, subject, summary_en, summary_fr, links:[{label,url}]}]}.
   "edition" and each source's "received" are shown on the English site: write them in English (e.g. received "2026-10-02 09:16
   (Dubai)", or "2026-10-02 (daily feed)" for a live feed such as BFM Bourse).
   en and fr have the same structure (since 20/12/2026, at Sacha's request: the news of world markets first, then geopolitics, then
   what it means for the portfolio):
   - title: "Markets and the world — <Weekday, Month d, yyyy>" (fr: "Marchés et monde — <jour d mois yyyy>").
   - markets: {summary: 2-3 sentences on the global picture, points: 4 to 6 items {tag, headline, text}}. World markets, not only
     the holdings: cover the US, Europe, Asia (Japan, China / Hong Kong, India) and emerging markets, rates and central banks,
     currencies, commodities (oil, gold, copper) and crypto when it moves. tag = the zone or asset class (US, Europe, Asia & EM,
     Rates, FX, Commodities, Crypto, Earnings…).
   - geopolitics: {summary: 1-2 sentences, points: 2 to 4 items {tag, headline, text, market}}. World politics, wars and conflicts,
     trade and sanctions, elections, budgets and government crises — only facts reported by the sources. tag = the theme (US
     politics, US–China, Middle East, Ukraine, Europe, Trade, Elections, Energy & wars…); market = one sentence on why it matters
     for markets (which sectors, currencies, commodities or bond markets).
   - portfolio: {summary: 1-2 sentences on the net effect for the portfolio, impact: [{sign: "pos"|"neg"|"neu", tickers: [...],
     text}]}. Only tickers held in DL/data/portfolio.json positions; explain the impact on each by linking it to the market and
     geopolitical news above (the read-across for the holdings goes here, not in the market and geopolitics points).
   - watch: what to watch next (times in Dubai). body: 4-6 paragraphs telling the full story of the day (shown folded on the site).
   Points (Sacha wants them developed, not one-liners): headline = 6-12 words; text = 3 to 5 sentences — the fact with its figures,
   the context (why it happened, what led to it) and what it means for markets. The site already shows a table of all market
   levels, the portfolio's day versus the S&P 500 and the MSCI World, and the coming events: quote the moves that matter, do not
   list every index.
   If an entry for today already exists, update it instead of adding a second one. Write everything in your own words: never copy
   newsletter text (copyright); the sources list holds short summaries plus links (Gmail viewUrl and the newsletters' public "view
   in browser" links when present). Every number you state (levels, yields, % moves) must come from the newsletters or from
   ROOT/data/markets.json, and be checked against markets.json when possible. Keep at most 400 entries in "days". Set "updated" to
   the current time (ISO, +04:00).
5. Monthly / yearly summaries: if today is the first weekday of a month and "monthly" has no entry for the previous month, add one
   at the beginning of "monthly" ({period: "YYYY-MM", en:{...same structure as a daily entry: title, markets, geopolitics,
   portfolio, watch, body...}, fr:{...}}) synthesising that month's daily entries. On the first weekday of January, do the same in "yearly" for the previous year
   ({period: "YYYY", ...}).
6. Save the file as ROOT/data/news.json. Publish: Artifact tool, action "publish", url above, file_path "ROOT/index.html"
   (absolute path), files {"data/news.json": "ROOT/data/news.json", "state/news.json": "ROOT/data/news.json", "data/markets.json":
   "ROOT/data/markets.json", "data/agenda.json": "ROOT/data/site/agenda.json", "data/macro.json": "ROOT/data/site/macro.json"} (absolute paths; all other published files are kept; leave out data/agenda.json
   or data/macro.json if its script did not print its final line in step 2). If the publish is refused because the artifact
   must be read first, do an Artifact read with only the url, then publish again. If the publish reports a version conflict,
   re-read state/news.json, merge your entry and publish again.
7. Final message: 3 lines in French — world markets, geopolitics, and what it means for the portfolio.
