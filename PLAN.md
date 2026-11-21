# Plan

## Decision (Fri 20 Nov, 7 PM ET)

- **Primary: Machina CAD De-ID.** Zero teams on the board 1 hour in. The barrier (140 GB in, 140 GB out
  per attempt, proprietary CAD formats) is one a cloud container absorbs. The board at the cutoff is
  final: no hidden final set, no rerun lottery. Category feedback per attempt, 20 attempts.
- **Secondary: RWX Blast Radius.** Exact local scorer, clear headroom, fits Python skills. Crowded
  (37 teams at 7 PM) and the final uses unseen kinds of change, so treat it as the second bet.
- **Dropped:** Databricks (leader at 2.06 s within a 20% noise band; needs elite hand-tuned Rust)
  and Mech Royale (no local simulator; final is free-for-all against other teams' bots, mostly luck).

## Who does what

- Yorg (team **sirPeasALot**, signed in): does the steps that need the signed-in site: get the Machina
  upload token, press submit, pick final entries. Everything else is automated.
- Claude session A (this HQ): Machina pipeline in a cloud container (60 GB disk, ~118 MB/s download).
- Claude session B: RWX selector in `yorgk/blast-radius`.

## Timeline

| When (ET) | Machina | RWX |
|---|---|---|
| Fri night | Sample-driven inventory of identifiers per format; streaming download/process/upload harness; attempt 1 (paths + text formats) | Starter submitted; coverage + fixture maps; synthetic labeled commits; v1 selector |
| Sat | Attempts 2-5: PDFs, OLE (Inventor, old SolidWorks), new SolidWorks via sldfile, archives, references | Hourly: biggest group of misses or waste, one fix, measure, submit |
| Sun by 9 AM | Final attempt uploaded and graded (grading can take up to 3 h) | Freeze, pick final commit |
| Sun 11 AM | Close | Close |

Machina grading can take up to 3 hours, so the last attempt worth starting begins by about 7 AM Sunday.
