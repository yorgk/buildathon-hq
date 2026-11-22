"""Class attributes / dict keys read while modules are imported and test modules collected.
Spies go on the classes that exist right after `import sqlglot`; then every other sqlglot module
and every test module is imported with recording on."""
import importlib, json, os, pkgutil, sys
sys.path.insert(0, "/tools")
import sqlglot
import brfork
brfork.OUT = None
brfork.install_spies(write=False, import_all=False)
class ModAttrs(set):
    """Records (owner, name, module being executed at module level)."""
    def add(self, item):
        f = sys._getframe(1)
        mod = "?"
        while f is not None:
            if f.f_code.co_name == "<module>":
                fn = f.f_code.co_filename
                if fn.startswith("/src/"):
                    mod = fn[5:]
                    break
            f = f.f_back
        set.add(self, (item[0], item[1], mod))
brfork.REC["attrs"] = ModAttrs()
brfork.ACTIVE = True
for m in pkgutil.walk_packages(sqlglot.__path__, "sqlglot."):
    if "integration" in m.name or m.name.endswith("__main__"):
        continue
    try:
        importlib.import_module(m.name)
    except Exception as e:
        print("fail", m.name, e, file=sys.stderr)
for root, _, files in os.walk("/src/tests"):
    for f in files:
        if f.endswith(".py") and (f.startswith("test_") or f == "helpers.py"):
            mod = os.path.relpath(os.path.join(root, f), "/src")[:-3].replace("/", ".")
            try:
                importlib.import_module(mod)
            except Exception as e:
                print("fail", mod, e, file=sys.stderr)
# core modules were imported before the spies existed: re-run their module code
for name in sorted(m for m in list(sys.modules) if m.startswith("sqlglot")):
    mod = sys.modules.get(name)
    if mod is None or not getattr(mod, "__file__", None):
        continue
    try:
        importlib.reload(mod)
    except Exception as e:
        print("reload fail", name, e, file=sys.stderr)
brfork.ACTIVE = False
R = brfork.REC
json.dump({"attrs": sorted(R["attrs"]), "keys": sorted([list(k[0]), k[1]] for k in R["keys"])},
          open("/src/impattrs.json", "w"))
print("attrs", len(R["attrs"]), "keys", len(R["keys"]), file=sys.stderr)
