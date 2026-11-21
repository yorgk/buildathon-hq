"""Map-building plugin: per-test executed lines (sqlglot/ + tests/) and opened files."""
import json, os, sys, threading
from collections import defaultdict

ROOT = "/src/"
MON = sys.monitoring
TOOL = MON.COVERAGE_ID
_cur = None          # key currently recording into
_data = defaultdict(lambda: defaultdict(set))   # key -> file -> lines
_opens = defaultdict(set)                         # key -> paths
_keep = {}

def _want(fn):
    r = _keep.get(fn)
    if r is None:
        r = _keep[fn] = fn.startswith(ROOT) and (fn.startswith(ROOT + "sqlglot/") or fn.startswith(ROOT + "tests/"))
    return r

def _line(code, line):
    fn = code.co_filename
    if _want(fn):
        _data[_cur][fn[len(ROOT):]].add(line)
    return MON.DISABLE

def _start_code(code, off):
    return MON.DISABLE if not _want(code.co_filename) else None

def _audit(event, args):
    if event == "open" and _cur is not None:
        p = args[0]
        if isinstance(p, (str, bytes, os.PathLike)):
            try:
                p = os.fsdecode(p)
            except Exception:
                return
            if p.startswith(ROOT):
                _opens[_cur].add(p[len(ROOT):])
            elif not p.startswith("/"):
                _opens[_cur].add("REL:" + p)

def _switch(key):
    global _cur
    _cur = key
    MON.restart_events()

def pytest_configure(config):
    MON.use_tool_id(TOOL, "brtrace")
    MON.register_callback(TOOL, MON.events.LINE, _line)
    MON.set_events(TOOL, MON.events.LINE)
    sys.addaudithook(_audit)
    _switch("<startup>")

import pytest

@pytest.hookimpl(hookwrapper=True)
def pytest_make_collect_report(collector):
    prev = _cur
    _switch("<collect>" + collector.nodeid)
    yield
    _switch(prev)

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    _switch("<setup>" + item.nodeid); yield; _switch("<idle>")

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    _switch(item.nodeid); yield; _switch("<idle>")

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_teardown(item):
    _switch("<teardown>" + item.nodeid); yield; _switch("<idle>")

def pytest_sessionfinish(session, exitstatus):
    wid = getattr(session.config, "workerinput", {}).get("workerid", "main")
    out = os.environ.get("BRTRACE_OUT", "/src/trace")
    os.makedirs(out, exist_ok=True)
    MON.set_events(TOOL, 0)
    res = {"lines": {k: {f: sorted(v) for f, v in d.items()} for k, d in _data.items()},
           "opens": {k: sorted(v) for k, v in _opens.items()}}
    with open(f"{out}/{wid}.json", "w") as fh:
        json.dump(res, fh)
