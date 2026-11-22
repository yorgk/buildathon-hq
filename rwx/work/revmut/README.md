# Reverted-upstream-commit validation set (RWX, measurement only; private)

121 patches against sqlglot eb11aec4: the reverse of recent upstream commits before the pin, made exact
against the pin (`rc_*` = only the sqlglot/ part reverted; `rf_*` = full revert that deletes no test).
Generator: scratch `bin/mutants_rev.py` in the RWX session. Labels: `rwx/work/revlab/<id>.json` from
`tools/label_full.py` (full suite, pytest -n 4, Python 3.13, `tools/requirements.lock`).

Shards (label_full.py SHARD 4): 0 = RWX main session, 1 = helper A, 2 = helper B, 3 = Machina session.
