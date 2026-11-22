"""Lines executed while importing every sqlglot module (pinned commit)."""
import importlib, json, pkgutil, sys
MON = sys.monitoring; T = MON.COVERAGE_ID
lines = {}
def cb(code, line):
    fn = code.co_filename
    if fn.startswith("/src/sqlglot/") or fn.startswith("/src/tests/"):
        lines.setdefault(fn[5:], set()).add(line)
    return MON.DISABLE
MON.use_tool_id(T, "imp"); MON.register_callback(T, MON.events.LINE, cb); MON.set_events(T, MON.events.LINE)
import sqlglot
for m in pkgutil.walk_packages(sqlglot.__path__, "sqlglot."):
    if "integration" in m.name or m.name.endswith("__main__"):
        continue
    try:
        importlib.import_module(m.name)
    except Exception as e:
        print("fail", m.name, e, file=sys.stderr)
MON.set_events(T, 0)
json.dump({k: sorted(v) for k, v in lines.items()}, open("/src/imp.json", "w"))
print(len(lines), sum(len(v) for v in lines.values()), file=sys.stderr)
