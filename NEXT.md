# Handoff (written Fri 20 Nov, ~10:05 PM ET) — read this first when resuming

## Standing
- **Machina: #1 with 374** (attempt 3). Others: team "67" 292 (unchanged copy), "We Asked ChatGPT" 271, whyMiso 158, prompt-gods 1.
- **RWX: practice 210.0 s (v1)**. v2 scored 747.4 s (2 misses, insertion bug) — never pick v2. **v5 `5a92b470b444008102b6591cc4cdb3e0546ca3b4`** = current final-safe candidate (sample 173.6 s, 0 misses on 89 labeled mutants). Submit at each hourly slot and **press "Pick as our final entry"** on the safest one with 0 missed.

## Machina attempts
| # | What | Status |
|---|---|---|
| 1 | probe (2.2k files, unchanged) | 4 |
| 3 | identities v3, redaction PDFs, OLE accounts | **374** |
| 4 | identities v4 (+450 people, all-caps, labels) — old PDF method; code a26c95a | uploading/submit Fri ~10:10 PM |
| 5 | abandoned (rename rule changed mid-run); never submit | — |
| 6 | v4 + **in-place PDF text** + OLE fixes + native-CAD rename protection; code 51b8178 | 3 machines, done ~10:45 PM; submit when complete |

Attempt-3 categories (to compare 4 and 6 against): leakage 2/20, pseudonym consistency 3/15, distinct 3/10,
relationships 11/20 (2 nc), engineering 10/15, OLE hidden 4/10, packaging 5/10 (2 nc), **scoped PDF 71/300,
same-identity PDFs 40/200, non-collision 2/100**, correspondence 171/200, OLE saved-account 1/25, OLE residue 1/25,
OLE preview 25/25, OLE integrity 25/25.

## Root causes found (see chat analysis) and fixes in attempt 6
- Pseudonyms were drawn after page content → stream-order readers (pypdf) saw deletion + text at end → consistency/collision near 0. **Fix: `pdfinplace.py`** rewrites Tj/TJ in content streams + Form XObjects, width-matched with Tz. 78% of occurrences now in place.
- Inventor people in Design Tracking set (`\x05Pypkizqi…` pid 41 Designer, 10 Checked By) were untouched → saved-account 1/25. Fixed.
- Accounts left in other OLE streams (odd offsets, fused into host names) → residue 1/25. File-local propagation fixed (0 residues / 100 files).
- Renaming native CAD files broke references (6.2% of drawing/model pairs) → correspondence −29, relationships −9. Native CAD + same-stem siblings per project now keep basenames.

## Next steps, in priority order (after reading attempt 4 and 6 breakdowns)
1. Compare 4 vs 3 (identity recall) and 6 vs 4 (in-place + OLE + renames). Attribute each category change.
2. In-place gaps (22% of occurrences): identities split across several Tj ops in one BT block; join adjacent shows.
3. Remaining leaks from `/tmp/leakaudit.py`-style audit: Form-XObject footers with no ToUnicode (ERMEC catalog), org names with odd suffixes.
4. Bug: one PDF raised `AttributeError: 'tuple' object has no attribute 'x'` in `_process_pdf` → falls back to bytes; in `process_pdf`, fall back to the in-place output instead.
4b. **Reliability (do first tomorrow, before the next attempt):** (a) a pool worker that dies (OOM) makes `imap_unordered`
   hang forever — switch run_attempt to `concurrent.futures.ProcessPoolExecutor`, catch `BrokenProcessPool`, fall back to
   byte-level copy for the in-flight files, and continue; (b) one file in batch 3 peaks at ~9.6 GB RSS (large archive
   members processed in memory) — stream zip members over ~200 MB through `process_big` instead of loading them.
   Never run audits on a machine while it is processing an attempt.
4c. Attempt-6 README defect list was generated from attempt-4 logs; regenerate from att6 files.jsonl if resubmitting.
5. Text-less PDFs (15%, half vector-lettered e.g. LIGO D-drawings, half scans): Tesseract OCR works (2.7 s/page) → redact + write pseudonym. Only if PDF categories still lag.
6. SolidWorks 2015+ compressed sections (raw DEFLATE, see cad-preview project) — only if leakage/relationships still lag.

## How to run an attempt (3 machines, ~25-30 min)
- Freeze identities: `python build_identities.py candidates.json FOCUS identities_vN.json` (needs persons.json, titleblock.json beside candidates.json). Copy to `machina/private/identities_attemptN.json`, commit, push.
- This machine: `run_attempt.py --manifest manifest.tsv --identities identities_attemptN.json --work attN --dest gs://builders-machina-submissions-1120/teams/32d5aa54-840a-4823-b563-a617a24228a3/attempt-N/ --cache focus --batch-gb 10 --only 0-4` (launch with setsid; ONE copy).
- Helper A session_01GadN8fQ971Xaceyb4jYktM → `--only 5-9`; Helper B session_01GadN8d1cDo7SiyPBGYuJsE → `--only 10-13`. Both have Yorg's standing approval. Tell them the exact commit SHA.
- Upload `code/` (git archive of the commit that ran) + `README.txt` (make_readme.py) to attempt-N/.
- Verify corpus object count = 188,722 before asking Yorg to submit.
- Token: 1 hour; Yorg presses "Get a new upload token"; request_credential for storage.googleapis.com. Uploader waits on 401.
- Machina: 2 submissions/hour, 20 total (used: 2 by Fri 10 PM).
