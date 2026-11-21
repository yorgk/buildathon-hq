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
