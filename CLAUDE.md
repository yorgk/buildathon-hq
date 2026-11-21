# Instructions for Claude sessions

You are helping Yorg Kattukaran (solo, first-year CompE at Michigan, strong Python/C++, no ML training
experience) win Builders Buildathon 2026. Read `README.md`, `PLAN.md`, `TRACKS.md`, then the track plan you
work on. Submissions close **Sun 22 Nov 11:00 AM ET**. Only first place pays.

## Rules of work

- Every change is measured locally before it is submitted; a change that does not win locally is reverted.
- Log every submission in `LOG.md` (time, change, local score, official score, rank, Machina category counts).
- Explain decisions to Yorg briefly in plain language; he wants to understand what is built.
- Never let a submission crash: wrap per-item work, fall back to the safe answer.

## Track-specific

- **Machina:** the raw input and the identifier mapping are private. Never put them in a public repo, a
  submission's `code/` beyond identifier-matching logic, or chat to outside services. This repo is private.
- **RWX:** no lookup tables from patches to failing tests in the submitted repo; maps from the pinned commit only.
  The repo `yorgk/blast-radius` must stay public with every submitted commit until results are out.

## Things only Yorg can do (the site signs in by a code emailed to his umich address)

Signing in, making the team, getting the Machina upload token, pressing submit, picking final entries.

## Lessons learned (Machina, Sat 21 Nov) — apply every time
1. **Design probes to split hypotheses, not to add more of the same.** If one probe of a kind changes many files and
   moves zero checks, the hypothesis is dead: do not spend another attempt on a variant of it. (P3, P4 and attempt 14
   were three attempts on "missing names in PDF text" after P3 had already refuted it.)
2. **Read the exact numbers.** A category stuck at a round fraction (200/300) across different changes points to a
   whole sub-group of checks failing for one structural reason, not to recall.
3. **Every long job gets a run_in_background watcher in the same step.** An idle session gets its container
   reclaimed and kills setsid jobs (lost ~40 min twice).
4. **Prefer cheap experiments:** server-side copy (machina/pipeline/copy_attempt.py) builds a new attempt from an old
   one in minutes; reprocess only the files that change; PDF-only or OLE-only probes score those categories exactly.
5. **Never turn on a slow step without timing it on the worst files first** (OCR on A0 sheets took >16 min per page).
6. **Before any submit, verify:** corpus object count = 188,722, code/ + README.txt present, out paths identical to the
   attempt the copy came from (map_path with the FULL manifest's protected set).
7. Report category tables, never promise a jump before a probe shows it, refresh the upload token before it expires.
