# Task: daily data & ratings update

Schedule: Tuesday → Saturday, 04:40 (Dubai). Processes the previous session's closes.

You maintain "Sacha's Portfolio", Sacha Villard's website. The reference site is the claude.ai Artifact
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx : its published files hold the site data (data/*) and the pipeline state
(state/*). It is the only copy of the site (Netlify dropped on 28 Nov 2026: free deploy credits too low).
The code is this repository. Project rule n°1: every figure is verified; never publish anything that failed a check.

TASK: daily data & ratings update (prices of the whole universe, 1/5 of the fundamentals — full cycle in 5 days —, macro
regime, scores, ratings, portfolio, track record). No user interaction: decide alone, report at the end.

ROOT = absolute path of this repository (`git rev-parse --show-toplevel`). Run the Bash commands from ROOT/pipeline unless stated.
PAGE SOURCE RULE: the page you publish is always ROOT/index.html exactly as it is in this repository (the repository is the
source of truth for the page and the code). If the live page differs from it, the live page is OLDER: never copy the live page
over ROOT/index.html, never edit it. Never commit, never push, never change the repository.

1. Setup. Bash: `bash ROOT/automation/setup.sh` (must end with "setup OK"), then `cd ROOT/pipeline && python3 state_io.py paths`
   (prints the JSON list of state files to restore).
2. Restore the state. Artifact tool, action "read", url above, paths = exactly the list printed above (do not pass out_dir).
   The result says where the files were saved: call that folder DL. A path reported as not found is fine (e.g. a track snapshot
   file of a new year). Then Bash:
   `cd ROOT/pipeline && python3 state_io.py unpack DL/state && cp DL/data/track_record.json ../data/site/`
   `wc -l ../data/universe_info.jsonl` (must be ≥ 9000 lines; otherwise stop and report).
3. Run, detached (never use pkill/killall): `cd ROOT/pipeline && (setsid nohup python3 run.py daily > run.log 2>&1 &)`.
   Wait until run.log contains "TERMINÉ" (usually 1-3 hours): use a Bash command with run_in_background, for example
   `cd ROOT/pipeline && until grep -q TERMINÉ run.log || ! pgrep -f "run.py daily" >/dev/null; do sleep 60; done; tail -5 run.log`
   (you are notified when it exits; if it is stopped by its time limit, start it again). Check progress with `tail -4 run.log`.
   If not finished after 4 hours, stop and report without publishing.
4. Verify: `cd ROOT/pipeline && python3 verify.py run.log`. It must end with "VÉRIFICATION OK" (lines starting with ATTENTION or
   INFO are not failures). If it reports ÉCHEC: read run.log; if a step failed on a transient network / rate-limit error, re-run
   only that step (e.g. "python3 portfolio.py", "MODE=daily python3 build.py", then "python3 export.py") and verify again;
   otherwise stop and report, without publishing.
   Then cross-check with a second source: Twelve Data get_quote for NVDA, AVGO and IBM; compare their last close with the
   "COURS DE CONTRÔLE" line printed by verify.py. Each difference must be < 2% (if a quote is unavailable, use Alpha Vantage
   GLOBAL_QUOTE). If any difference ≥ 2%, investigate (date of the last bar, split) and do not publish unless explained and fixed.
4b. Weekly email (only once step 4 has passed). Bash: `cd ROOT/pipeline && python3 weekly_email.py build`. The same command also
   prepares a short email on the day the 200-day market signal changes (month-end decision, REVIEW_DATE then looks like
   signal:YYYY-MM-DD): handle it exactly the same way.
   If it prints a line starting with "PAS D'E-MAIL", skip this step. If it prints "E-MAIL À ENVOYER", read the JSON file it names
   (keys subject, body, html, review_date). Recipient: Bash `printenv REPORT_EMAIL` (Sacha's own address, kept only in the
   environment settings: never write it in a file, a commit or a message, use it only in the Gmail call). If it is empty, use the
   address the newest newsletter from ft.com or cnbc.com was sent to (Gmail search_threads, then get_message). Gmail send_message:
   to = [that address], subject = subject, htmlBody = html, body = body. Only if the send succeeded:
   `cd ROOT/pipeline && python3 weekly_email.py sent REVIEW_DATE` (REVIEW_DATE = review_date from the file). A failed send never
   blocks the publication: report it in the final message.
5. Save the state: `cd ROOT/pipeline && python3 state_io.py pack`
6. Publish. Bash: `cd ROOT/pipeline && python3 state_io.py publishmap` (prints the JSON map {published path: local file} of every
   data and state file to publish; news files are excluded because the news tasks own them). Artifact tool, action "publish",
   url above, file_path "ROOT/index.html" (absolute path), files = exactly that map. If the publish is refused because the
   artifact must be read first, do an Artifact read with only the url, then publish again with the same arguments. On a version
   conflict, publish again with the same files (your data files are newer).
7. Final message, in French, 7 lines max: date of the data, macro phase, rating distribution, portfolio value and YTD, any rating
   change on a portfolio line (compare with the previous entry of data/track_record.json "portfolio"), the track record line
   printed by verify.py (INFO Track record …), and the published-model line (INFO Modèle B offensif …: the published model
   since 3 Dec 2026 vs the former model tracked alongside, weekly review date, underperformance alert status), the 200-day market
   signal line (INFO or ATTENTION Signal 200 jours …), and whether an email was sent (weekly review / signal change / none / error).
   If verify.py printed "ATTENTION FRED_API_KEY absente", add one line saying the FRED API key is missing from the environment.
