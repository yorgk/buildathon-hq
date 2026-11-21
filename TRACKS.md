# The four tracks (as published at kickoff, Fri 20 Nov)

Official docs for each are in `kits/`. Submission limits are per hour, never unlimited.

## RWX - Blast Radius (secondary)

- **Task:** for each patch to sqlglot (pinned at `eb11aec4be8cb2122afe713a4816662c3f0fb2fa`), print which
  tests to run, split over up to 8 workers: `{"commit": "k7q2", "workers": [[12, 845], [3]]}`. `[]` runs nothing.
- **Score, lower wins:** per commit, busiest worker's recorded test seconds + 2 s per worker; +300 s per
  commit that leaves out any failing test; + your container's CPU seconds. Middle of 3 runs. Baseline 1614.1 s.
- **Build:** network, 4 cores, 8 GB, 10 min; may clone sqlglot at the pinned commit and run its tests.
  Repo ≤ 20 MB, no submodules/LFS. Downloads only from PyPI/npm/Docker Hub, GitHub releases at a tag, sqlglot at eb11aec.
- **Run:** no network, 2 cores, 4 GB, 3 min per batch (4.5 min in the final, ~1.5× commits), user nobody,
  read-only disk, 64 MB /tmp, ≤ 256 processes, stdout ≤ 2 MB, logs to stderr.
- **Rules:** no table from a patch or kind of edit to failing tests ("top entries are read"); maps built
  from the pinned commit (coverage, imports, fixtures) are allowed. Keep the repo public with every submitted commit.
- **Fails means:** pytest failure, error or timeout, or the file cannot import. A test with subtests is one test.
  `SKIP_INTEGRATION=0` was set when labeling, so executor tests can fail.
- **Submit:** 1 an hour to start (may be raised). You see simulated s, CPU s and miss count per run, never which commit.
- **Final:** chosen commit (default best) on unseen commits including new kinds of change; top 5 rescored
  5× on an idle machine. Scores within 1 s of the best tie and the earliest submission wins.
- **Sample (kit):** 30 commits, 1,620 tests, 103 s total. 14 of 30 break nothing. Kinds: code, fixture
  (`tests/fixtures/optimizer/*.sql`), comment, multi. Slowest test `test_parser.py::TestParser::test_max_nodes` 28.8 s.
  Perfect selection on the sample ≈ 94 s.

## Machina - CAD De-ID (primary)

- **Task:** de-identify 139.7 GB / 188,722 files with consistent pseudonyms, keeping every engineering file usable
  and links intact. Replace company and person names, accounts, contact details, domains, addresses, logos,
  identifying project or part names and numbers. Same identity → same pseudonym everywhere; distinct stay
  distinct; meaningful pseudonyms, not blanks. Cover visible text and images, file and folder names, PDF metadata
  and attachments, native CAD properties, embedded previews, archive contents. Preserve geometry, dimensions,
  tolerances, units, materials, configurations, BOMs, references; rename a file and update its references
  together; keep native files; leave format-required keys alone. Document defects and omissions in README.txt.
- **Input:** `https://machina-input.joinbuilders.org` (`get-input.sh`, `manifest.tsv`). No AWS needed.
- **Hand in:** `attempt-N/{corpus/, code/, README.txt}` uploaded with `upload.py` to
  `gs://builders-machina-submissions-1120/teams/<team-id>/attempt-N/` using a 1-hour token from the signed-in
  track page (`Authorization: Bearer` to storage.googleapis.com); then submit that path on the page.
  Upload the full output again for every attempt.
- **Score, higher wins:** checks passed out of 1,000, with a per-category count. Baseline 292 (input unchanged).
  Grading usually < 20 min, up to 3 h. Scorer reads ≤ 400,000 objects, skips files > 2 GB, must find checked files
  within 12 GB of downloads and 1 h. Keep each file's extension and the non-identifying parts of its path.
- **Limits:** 20 scored attempts in all (the page overrides challenge.pdf's 3), 2 submissions an hour, one at a time.
  Rejected ones (bad location, empty corpus, over limits) use no attempt. They may regrade everyone with a stricter grader.
- **Final:** the board at the cutoff. Nothing new is graded.

## Databricks - Shopping Sessions (dropped)

- 60M dirty clickstream events → two exact daily Parquet tables (`user_daily`, `campaign_daily`). Rules in
  `kits/databricks/rules.md`: CSV dialect, 3 timestamp forms, dedup, transitive ID linking, 30-min sessions,
  last-click attribution within 7 days, assists. Exactly right or nothing; then fastest wins.
- Run: 8 vCPU, 24 GB, no network. Practice ~20M events; final ~60M, capped at 3 min, top 5 retimed on an idle machine.
- 2 submissions an hour. Baseline 171.9 s; leader 2.06 s one hour in. Practice gaps < 20% are noise.

## Builders - Mech Royale (dropped)

- Bot for a 16-mech battle royale on a LiDAR map of OSU. Placement points: mean of (16 − place). 50 ms per tick,
  1 CPU, 512 MB. No local simulator (check.py replays recorded observations only). Practice: 48 matches vs house bots,
  4 submissions an hour. Final: top 32 qualify, top 16 play 64 matches against each other.
