# RWX Blast Radius: plan

Code lives in the public repo `yorgk/blast-radius` (Dockerfile at its top, MIT license). See `../TRACKS.md`
and `../kits/rwx/` for the exact rules.

## Cost model, in one line

Per commit: max worker load + 2 s × workers + 300 s if any failing test is left out, plus all CPU your
container uses. Running tests yourself costs full CPU seconds (no 8-way split), so prefer selecting over running.

## Selector, layered (see RESEARCH.md for why line coverage alone is unsafe in Python)

1. Parse the patch: changed files, hunks, old/new line numbers.
2. Comment/whitespace-only: compare `ast.dump` before and after; identical → `[]`.
3. Changes inside function bodies → tests whose per-test coverage hits those lines (coverage.py contexts),
   mapped at the function level for robustness.
4. Module-level / class-body changes (dialect token maps, parser function tables, generator TRANSFORMS):
   wider net. Tests that read the changed name (attribute-access tracing), else all tests importing that module.
5. Test file edits → the tests defined in the edited ranges (plus fixtures they use).
6. Fixture/data edits (`tests/fixtures/**`) → tests that opened that file (trace `open`), at test granularity,
   e.g. a line in `optimizer/isolate_table_selects.sql` → the one optimizer test that reads it.
7. Bin-pack: LPT onto k workers, pick k minimising max load + 2k; isolate `test_max_nodes` (28.8 s).
8. Never crash: any parse error → safe fallback (all tests of touched modules).

## Measurement

- Local scorer from the kit on the 30 sample commits.
- Synthetic set: a few hundred mutants of sqlglot at the pinned commit (operator swaps, constant changes, map
  entry edits, fixture edits, comment edits, test edits, multi-file), labeled by running the real suite in the
  pinned image. Used only to measure; never shipped (no lookup tables).
- Submit at most once an hour, only changes that win locally. Log in `../LOG.md`.
