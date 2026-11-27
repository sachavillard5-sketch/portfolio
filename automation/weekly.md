# Task: weekly full rebuild

Schedule: Sunday, 05:05 (Dubai). Everything the daily task does, plus a new world screening (IPOs and companies that became
eligible), the fiches of the new companies, a full deep analysis of the tight universe (MODE=full) and the second-source check
of the non-US Strong Buy candidates.

Context, ROOT, project rule n°1 and the reference site: see automation/daily.md (same site, same artifact url
https://claude.ai/artifact/AqdzhVbPMrvdY54EjpsXpx, same Netlify site). No user interaction: decide alone, report at the end.

1-2. Setup and restore the state exactly as steps 1 and 2 of automation/daily.md.
3. Run, detached: `cd ROOT/pipeline && (setsid nohup python3 run.py weekly > run.log 2>&1 &)`, then wait for "TERMINÉ" in run.log as
   in automation/daily.md step 3 (the process to watch is "run.py weekly"; usually 2-4 hours). If not finished after 7 hours, stop
   and report without publishing.
4. Verify exactly as step 4 of automation/daily.md (verify.py, then the Twelve Data / Alpha Vantage cross-check of NVDA, AVGO, IBM).
5. Second source for the non-US Strong Buy candidates (US companies are already cross-checked with the SEC):
   `cd ROOT/pipeline && python3 second_check.py list 10`. For each candidate printed (at most 10), read the annual income statement
   on stockanalysis.com (https://stockanalysis.com/quote/<exchange>/<ticker>/financials/ — find the page with its search if the url
   differs; WebFetch, or curl if WebFetch is unavailable) and record the latest fiscal year:
   `python3 second_check.py add SYM FY_END REVENUE NET_INCOME ["short note"]` (FY_END = fiscal year end date AAAA-MM-JJ read on the
   second source; amounts in units of the reporting currency, e.g. 98681000000). Never invent a figure: if the page cannot be read,
   skip the company. If at least one company was added: `python3 rescore.py && python3 export.py && python3 verify.py run.log`
   (must end with "VÉRIFICATION OK").
6. Save the state, publish and copy to Netlify exactly as steps 5, 6 and 6b of automation/daily.md, with
   DEPLOY_TITLE="Weekly rebuild".
7. Final message, in French, 6 lines max: date of the data, number of new companies, macro phase, rating distribution, portfolio
   value and YTD, second-source checks done (confirmed / conflicts), and the Netlify result (OK / skipped / error).
