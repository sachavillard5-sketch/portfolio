# Task: afternoon news update

Schedule: Monday → Friday, 17:35 (Dubai).

You maintain "Sacha's Portfolio", Sacha Villard's website, published as the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx (its published files hold the data and the state) and copied to Netlify,
Sacha's public address https://sacha-villard-portfolio.netlify.app (step 5b). The code is this repository.
Project rule n°1: every figure is verified; never publish anything that failed a check. Write the brief in English AND French.
ROOT = absolute path of this repository (`git rev-parse --show-toplevel`).

TASK: afternoon update of today's News (Dubai date) with the US-side newsletters.

1. Artifact tool, action "read", url above, paths ["state/news.json","data/portfolio.json"] (do not pass out_dir). The result says
   where the files were saved: call that folder DL.
2. Bash: `bash ROOT/automation/setup.sh` (must end with "setup OK"), then `cd ROOT/pipeline && python3 market_snapshot.py` (writes
   ../data/markets.json with fresh levels, day / YTD / 3-year / 5-year changes, and a FRED cross-check of the S&P 500, Nasdaq 100
   and Dow Jones; if a line printed ends with MISMATCH or a flag, investigate before using that figure).
3. Gmail (Sacha's inbox): search_threads with query "from:(ft.com OR cnbc.com) newer_than:1d". Read with get_message (PLAIN_TEXT)
   every newsletter received today that is not already listed in today's "sources" (compare subjects): typically CNBC Morning
   Squawk, CNBC other newsletters, FT afternoon/US briefing, FT US Top Stories, FT Emerging Markets New York. Also read
   https://www.tradingsat.com/ for the BFM Bourse close of European markets — WebFetch, or curl if WebFetch is unavailable.
4. Load DL/state/news.json. Find today's entry in "days" (date = today, Dubai). If it exists: update it — keep the same JSON
   structure (date, edition, en {title, key_points: 3 items {tag, headline, text}, impact: [{sign:"pos"|"neg"|"neu", tickers:[...],
   text}], watch, body: 4-6 paragraphs}, fr {same, in French}, sources [{source, received, subject, summary_en, summary_fr,
   links:[{label,url}]}]); re-rank the 3 key points with the new information, rewrite the impact on held tickers, the watch line
   and the body so they read as one coherent brief, append the new sources, and set edition to say it now includes the morning
   and afternoon newsletters. "edition" and each source's "received" are shown on the English site: write them in English (e.g.
   received "2026-10-02 16:32 (Dubai)", or "2026-10-02 (daily feed)" for a live feed such as BFM Bourse). Key points (Sacha wants
   them developed, not one-liners): tag = one word; headline = 6-12 words; text = 3 to 5 sentences that develop the point — the
   fact with its figures, the context (why it happened, what led to it), what it means for markets, and the read-across for the
   portfolio's holdings when relevant. If it does not exist (morning run failed), create it at the beginning of "days" with all of
   today's newsletters. Use only tickers held in DL/data/portfolio.json positions for "impact". Write everything in your own
   words: never copy newsletter text (copyright); the sources list holds short summaries plus links (Gmail viewUrl and public
   "view in browser" links when present). Every number you state must come from the newsletters or from ROOT/data/markets.json,
   and be checked against markets.json when possible. Set "updated" to the current time (ISO, +04:00).
5. Save as ROOT/data/news.json. Publish: Artifact tool, action "publish", url above, file_path "ROOT/index.html" (absolute path),
   files {"data/news.json": "ROOT/data/news.json", "state/news.json": "ROOT/data/news.json", "data/markets.json":
   "ROOT/data/markets.json"} (absolute paths; all other published files are kept). If the publish is refused because the artifact
   must be read first, do an Artifact read with only the url, then publish again. On a version conflict, re-read state/news.json,
   merge your changes into it and publish again.
5b. Copy the update to Netlify, only after step 5 succeeded (only these two files change; the rest of the Netlify site is kept):
   `cd ROOT/pipeline && NETLIFY_TOKEN=proxy-injected DEPLOY_TITLE="Afternoon news" python3 netlify_deploy.py fd54d8a5-747e-4a54-be2c-6d1954a39536 ../index.html data/news.json=ROOT/data/news.json data/markets.json=ROOT/data/markets.json`
   The real Netlify key is added by the network proxy of the "portfolio" environment: never ask for it, never write a key anywhere.
   It must print a line starting with "Netlify OK" or "Netlify : rien à envoyer". If it fails, retry once; if it still fails, do
   not block (the claude.ai site is already published) and mention it in the final message.
6. Final message: 3 lines in French — the 3 key points of the day — plus one line with the Netlify result (OK / skipped / error).
