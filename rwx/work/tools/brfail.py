import json, os
_failed = set(); _collerr = []
def pytest_runtest_logreport(report):
    if report.failed:
        _failed.add(report.nodeid)
def pytest_collectreport(report):
    if report.failed:
        _collerr.append(report.nodeid)
def pytest_sessionfinish(session, exitstatus):
    if hasattr(session.config, "workerinput"):
        return
    out = os.environ.get("BRFAIL_OUT")
    if out:
        json.dump({"failed": sorted(_failed), "collerr": _collerr, "exit": int(exitstatus)}, open(out, "w"))
