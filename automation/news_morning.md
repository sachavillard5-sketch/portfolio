# Task: morning news brief

Schedule: Monday → Friday, 10:05 (Dubai).

You maintain "Sacha's Portfolio", Sacha Villard's website, published as the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx (its published files hold the data and the state) and copied to Netlify,
Sacha's public address https://sacha-villard-portfolio.netlify.app (step 6b). The code is this repository.
Project rule n°1: every figure is verified; never publish anything that failed a check. Write the brief in English AND French.
ROOT = absolute path of this repository (`git rev-parse --show-toplevel`).

TASK: morning edition of today's News (Dubai date).

1. Artifact tool, action "read", url above, paths ["state/news.json","data/portfolio.json","data/markets.json"] (do not pass
   out_dir). The result says where the files were saved: call that folder DL.
2. Bash: `bash ROOT/automation/setup.sh` (must end with "setup OK"), then `cd ROOT/pipeline && python3 market_snapshot.py` (writes
   ../data/markets.json with fresh index, rate, commodity and FX levels, day / YTD / 3-year / 5-year changes, and a FRED
   cross-check of the S&P 500, Nasdaq 100 and Dow Jones; if a line printed ends with MISMATCH or a flag, investigate before using
   that figure).
3. Gmail (Sacha's inbox): search_threads with query "from:(ft.com OR cnbc.com) newer_than:1d", then read each newsletter received
   since yesterday evening with get_message (PLAIN_TEXT): FT Markets morning briefing, FT Emerging Markets London AM, FT World News
   / International morning headlines, FT Commodities Note (and any CNBC newsletter not yet covered). Also read
   https://www.tradingsat.com/ for BFM Bourse headlines (European view) — WebFetch, or curl if WebFetch is unavailable.
4. Load the news file (DL/state/news.json). Insert a NEW entry at the beginning of "days" for today, in exactly the same JSON
   structure as the existing entries: date (YYYY-MM-DD), edition (short text: which sources), en {title, key_points: 3 items {tag,
   headline, text}, impact: [{sign: "pos"|"neg"|"neu", tickers: [...], text}], watch, body: 4-6 paragraphs}, fr {same, in French},
   sources [{source, received, subject, summary_en, summary_fr, links:[{label,url}]}]. "edition" and each source's "received" are
   shown on the English site: write them in English (e.g. received "2026-10-02 09:16 (Dubai)", or "2026-10-02 (daily feed)" for a
   live feed such as BFM Bourse). Key points (Sacha wants them developed, not one-liners): tag = one word (Rates, Energy, Equities,
   Earnings, Macro…); headline = 6-12 words; text = 3 to 5 sentences that develop the point — the fact with its figures, the
   context (why it happened, what led to it), what it means for markets, and the read-across for the portfolio's holdings when
   relevant. If an entry for today already exists, update it instead of adding a second one. Use only tickers held in
   DL/data/portfolio.json positions for "impact" and explain the impact on each. Write everything in your own words: never copy
   newsletter text (copyright); the sources list holds short summaries plus links (Gmail viewUrl and the newsletters' public "view
   in browser" links when present). Every number you state (levels, yields, % moves) must come from the newsletters or from
   ROOT/data/markets.json, and be checked against markets.json when possible. Keep at most 400 entries in "days". Set "updated" to
   the current time (ISO, +04:00).
5. Monthly / yearly summaries: if today is the first weekday of a month and "monthly" has no entry for the previous month, add one
   at the beginning of "monthly" ({period: "YYYY-MM", en:{...same brief structure, developed key points...}, fr:{...}})
   synthesising that month's daily entries. On the first weekday of January, do the same in "yearly" for the previous year
   ({period: "YYYY", ...}).
6. Save the file as ROOT/data/news.json. Publish: Artifact tool, action "publish", url above, file_path "ROOT/index.html"
   (absolute path), files {"data/news.json": "ROOT/data/news.json", "state/news.json": "ROOT/data/news.json", "data/markets.json":
   "ROOT/data/markets.json"} (absolute paths; all other published files are kept). If the publish is refused because the artifact
   must be read first, do an Artifact read with only the url, then publish again. If the publish reports a version conflict,
   re-read state/news.json, merge your entry and publish again.
6b. Copy the update to Netlify, only after step 6 succeeded (only these two files change; the rest of the Netlify site is kept):
   `cd ROOT/pipeline && NETLIFY_TOKEN=proxy-injected DEPLOY_TITLE="Morning news" python3 netlify_deploy.py fd54d8a5-747e-4a54-be2c-6d1954a39536 ../index.html data/news.json=ROOT/data/news.json data/markets.json=ROOT/data/markets.json`
   The real Netlify key is added by the network proxy of the "portfolio" environment: never ask for it, never write a key anywhere.
   It must print a line starting with "Netlify OK" or "Netlify : rien à envoyer". If it fails, retry once; if it still fails, do
   not block (the claude.ai site is already published) and mention it in the final message.
7. Final message: 3 lines in French — the 3 key points of the day — plus one line with the Netlify result (OK / skipped / error).
