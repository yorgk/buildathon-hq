"""Map-building plugin, isolated mode: every test runs in a forked child of a parent that
has collected everything and imported all of sqlglot (no test has run in the parent).
Records per test: lines executed (sqlglot/, tests/), files opened, class attributes read
(owner class, name) and keys looked up in class-level dicts/sets."""
import enum, importlib, json, os, pkgutil, sys, types
from collections import defaultdict
import pytest

ROOT = "/src/"
MON = sys.monitoring
TOOL = MON.COVERAGE_ID
OUT = os.environ.get("BRFORK_OUT", "/src/fork")
REC = {"lines": defaultdict(set), "opens": set(), "attrs": set(), "keys": set()}
ACTIVE = False
_keep = {}

def _want(fn):
    r = _keep.get(fn)
    if r is None:
        r = _keep[fn] = fn.startswith(ROOT + "sqlglot/") or fn.startswith(ROOT + "tests/")
    return r

def _line(code, line):
    if ACTIVE:
        fn = code.co_filename
        if _want(fn):
            REC["lines"][fn[len(ROOT):]].add(line)
    return MON.DISABLE

def _audit(event, args):
    if ACTIVE and event == "open":
        try:
            p = os.fsdecode(args[0])
        except Exception:
            return
        if not p.endswith((".pyc", ".py")):
            REC["opens"].add(p[len(ROOT):] if p.startswith(ROOT) else "REL:" + p)

def keyname(k):
    if isinstance(k, str):
        return k
    if isinstance(k, enum.Enum):
        return k.name
    if isinstance(k, type):
        return k.__name__
    return None

CLASSNAME = {}

class Spy:
    __slots__ = ("name", "val")
    def __init__(self, name, val):
        self.name, self.val = name, val
    def __get__(self, inst, owner=None):
        if owner is None:
            owner = type(inst)
        if ACTIVE:
            REC["attrs"].add((CLASSNAME.get(owner) or _cname(owner), self.name))
        return self.val

class FnSpy(Spy):
    __slots__ = ()
    def __get__(self, inst, owner=None):
        if owner is None:
            owner = type(inst)
        if ACTIVE:
            REC["attrs"].add((CLASSNAME.get(owner) or _cname(owner), self.name))
        return self.val.__get__(inst, owner)

def _resolves(c):
    obj = sys.modules.get(c.__module__)
    for part in c.__qualname__.split("."):
        obj = getattr(obj, part, None) if obj is not None else None
        if isinstance(obj, Spy):
            obj = obj.val
    return obj is c

def _cname(c):
    n = CLASSNAME.get(c)
    if n is None:
        n = f"{c.__module__}:{c.__qualname__}"
        if not _resolves(c):
            n += f"#{id(c):x}"
        CLASSNAME[c] = n
    return n

def _mk(tag):
    def logk(self, k):
        if ACTIVE:
            try:
                kn = keyname(k)
            except Exception:
                kn = None
            REC["keys"].add((self._br, kn if kn is not None else "?"))
    def logall(self):
        if ACTIVE:
            REC["keys"].add((self._br, "*"))
    return logk, logall

class LogDict(dict):
    _br = None
    def __getitem__(self, k): _dk(self, k); return dict.__getitem__(self, k)
    def get(self, k, d=None): _dk(self, k); return dict.get(self, k, d)
    def __contains__(self, k): _dk(self, k); return dict.__contains__(self, k)
    def __iter__(self): _da(self); return dict.__iter__(self)
    def keys(self): _da(self); return dict.keys(self)
    def values(self): _da(self); return dict.values(self)
    def items(self): _da(self); return dict.items(self)
    def copy(self): _da(self); return dict(dict.items(self))
    def __len__(self): _da(self); return dict.__len__(self)
    def __or__(self, o): _da(self); return dict(dict.items(self)) | o
    def __ror__(self, o): _da(self); return o | dict(dict.items(self))
    def __reduce__(self): return (dict, (dict(dict.items(self)),))

class LogSet(set):
    _br = None
    def __contains__(self, k): _dk(self, k); return set.__contains__(self, k)
    def __iter__(self): _da(self); return set.__iter__(self)
    def __len__(self): _da(self); return set.__len__(self)
    def __reduce__(self): return (set, (set(set.__iter__(self)),))

class LogFrozenSet(frozenset):
    _br = None
    def __contains__(self, k): _dk(self, k); return frozenset.__contains__(self, k)
    def __iter__(self): _da(self); return frozenset.__iter__(self)
    def __len__(self): _da(self); return frozenset.__len__(self)
    def __reduce__(self): return (frozenset, (frozenset(frozenset.__iter__(self)),))

_dk, _da = _mk("d")

def _wrap(val, tag):
    t = type(val)
    try:
        if t is dict:
            w = LogDict(val)
        elif t is set:
            w = LogSet(val)
        elif t is frozenset:
            w = LogFrozenSet(val)
        else:
            return val
        w._br = tag
        return w
    except Exception:
        return val

def child_mode(d):
    """Inside a multiprocessing worker spawned by a test: record everything, dump at exit."""
    global ACTIVE, OUT
    import atexit
    OUT = None
    MON.use_tool_id(TOOL, "brfork-child")
    MON.register_callback(TOOL, MON.events.LINE, _line)
    sys.addaudithook(_audit)
    try:
        install_spies(write=False)
    except Exception as e:
        print("brfork child: spies failed", e, file=sys.stderr)
    MON.set_events(TOOL, MON.events.LINE)
    ACTIVE = True
    def dump():
        global ACTIVE
        ACTIVE = False
        MON.set_events(TOOL, 0)
        res = {"lines": {f: sorted(v) for f, v in REC["lines"].items()},
               "opens": sorted(REC["opens"]), "attrs": sorted(REC["attrs"]),
               "keys": sorted([list(k[0]), k[1]] for k in REC["keys"])}
        with open(os.path.join(d, f"{os.getpid()}.json"), "w") as fh:
            json.dump(res, fh)
    atexit.register(dump)

def install_spies(write=True, import_all=True):
    for m in ([] if not import_all else pkgutil.walk_packages(importlib.import_module("sqlglot").__path__, "sqlglot.")):
        if "integration" in m.name or m.name.endswith("__main__"):
            continue
        try:
            importlib.import_module(m.name)
        except Exception as e:
            print("brfork: import fail", m.name, e, file=sys.stderr)
    classes, seen = [], set()
    def walk(c, modname):
        if id(c) in seen:
            return
        seen.add(id(c))
        if c.__module__ != modname:
            return
        classes.append(c)
        for v in list(c.__dict__.values()):
            if isinstance(v, type):
                walk(v, modname)
    for name, mod in list(sys.modules.items()):
        if name.startswith("sqlglot") and isinstance(mod, types.ModuleType):
            for v in list(vars(mod).values()):
                if isinstance(v, type):
                    walk(v, name)
    allc = {}
    def addc(c):
        if id(c) in allc or not (c.__module__ or "").startswith("sqlglot"):
            return
        allc[id(c)] = c
        for b in c.__bases__:
            addc(b)
        if not issubclass(c, type):
            for sc in type.__subclasses__(c):
                addc(sc)
    for c in classes:
        addc(c)
    classes = list(allc.values())
    n = 0
    for c in classes:
        if issubclass(c, (enum.Enum, type, BaseException)):
            continue
        cn = _cname(c)
        for name, val in list(c.__dict__.items()):
            if name.startswith("__") and name.endswith("__"):
                continue
            if isinstance(val, types.FunctionType) and not val.__qualname__.startswith(c.__qualname__ + "."):
                try:
                    setattr(c, name, FnSpy(name, val)); n += 1
                except Exception:
                    pass
                continue
            if isinstance(val, (types.FunctionType, staticmethod, classmethod, property, type, Spy)):
                continue
            if hasattr(type(val), "__get__"):
                continue
            try:
                setattr(c, name, Spy(name, _wrap(val, (cn, name))))
                n += 1
            except Exception:
                pass
    print(f"brfork: spied {n} attributes on {len(classes)} classes", file=sys.stderr)
    if not write:
        return
    hier = {_cname(c): [_cname(b) for b in c.__bases__ if (b.__module__ or "").startswith("sqlglot")]
            for c in allc.values()}
    with open(os.path.join(OUT, "_classes.json"), "w") as fh:
        json.dump(hier, fh)

def pytest_configure(config):
    if hasattr(config, "workerinput"):
        pass
    MON.use_tool_id(TOOL, "brfork")
    MON.register_callback(TOOL, MON.events.LINE, _line)
    sys.addaudithook(_audit)

def pytest_collection_finish(session):
    os.makedirs(OUT, exist_ok=True)
    install_spies()

@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    global ACTIVE
    fn = os.path.join(OUT, item.nodeid.replace("/", "_").replace("::", "__") + ".json")
    pid = os.fork()
    if pid == 0:
        outcome = []
        cdir = fn + ".children"
        os.makedirs(cdir, exist_ok=True)
        os.environ["BR_CHILD_DIR"] = cdir
        try:
            MON.set_events(TOOL, MON.events.LINE)
            MON.restart_events()
            ACTIVE = True
            from _pytest.runner import runtestprotocol
            reports = runtestprotocol(item, nextitem=None, log=False)
            ACTIVE = False
            MON.set_events(TOOL, 0)
            outcome = [r.outcome for r in reports]
            import glob as _g, shutil as _sh, gc as _gc
            _gc.collect()
            try:
                import multiprocessing as _mp
                for _c in _mp.active_children():
                    _c.join(60)
            except Exception:
                pass
            for cf in _g.glob(cdir + "/*.json"):
                try:
                    cd = json.load(open(cf))
                except Exception:
                    continue
                for f, ls in cd["lines"].items():
                    REC["lines"][f].update(ls)
                REC["opens"].update(cd["opens"])
                REC["attrs"].update(tuple(a) for a in cd["attrs"])
                REC["keys"].update((tuple(k[0]), k[1]) for k in cd["keys"])
            res = {"id": item.nodeid, "outcome": outcome,
                   "lines": {f: sorted(v) for f, v in REC["lines"].items()},
                   "opens": sorted(REC["opens"]),
                   "attrs": sorted(REC["attrs"]),
                   "keys": sorted([list(k[0]), k[1]] for k in REC["keys"])}
            with open(fn, "w") as fh:
                json.dump(res, fh)
        except BaseException as e:
            try:
                with open(fn + ".err", "w") as fh:
                    fh.write(repr(e))
            except Exception:
                pass
        finally:
            os._exit(0)
    os.waitpid(pid, 0)
    return True
