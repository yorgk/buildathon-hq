"""For each line run while importing sqlglot modules / collecting test modules: which module's
module-level code was executing (innermost) at the time."""
import importlib, json, os, pkgutil, sys
MON = sys.monitoring; T = MON.COVERAGE_ID
lines = {}
def cb(code, line):
    fn = code.co_filename
    if fn.startswith("/src/sqlglot/") or fn.startswith("/src/tests/"):
        f = sys._getframe(1)
        mod = "?"
        while f is not None:
            if f.f_code.co_name == "<module>" and f.f_code.co_filename.startswith("/src/"):
                mod = f.f_code.co_filename[5:]
                break
            f = f.f_back
        lines.setdefault(fn[5:], {}).setdefault(line, set()).add(mod)
    return MON.DISABLE
MON.use_tool_id(T, "imp3"); MON.register_callback(T, MON.events.LINE, cb); MON.set_events(T, MON.events.LINE)
import sqlglot
mods = [m.name for m in pkgutil.walk_packages(sqlglot.__path__, "sqlglot.") if "integration" not in m.name and not m.name.endswith("__main__")]
for root, _, files in os.walk("/src/tests"):
    for f in files:
        if f.endswith(".py") and (f.startswith("test_") or f == "helpers.py"):
            mods.append(os.path.relpath(os.path.join(root, f), "/src")[:-3].replace("/", "."))
for name in mods:
    MON.restart_events()
    try:
        importlib.import_module(name)
    except Exception as e:
        print("fail", name, e, file=sys.stderr)
# core modules imported before the loop: re-run their module code once more to attribute
for name in sorted(m for m in list(sys.modules) if m.startswith("sqlglot")):
    mod = sys.modules.get(name)
    if mod is None or not getattr(mod, "__file__", None):
        continue
    MON.restart_events()
    try:
        importlib.reload(mod)
    except Exception:
        pass
MON.set_events(T, 0)
json.dump({f: {str(l): sorted(m) for l, m in d.items()} for f, d in lines.items()}, open("/src/imp3.json", "w"))
print(len(lines), file=sys.stderr)
