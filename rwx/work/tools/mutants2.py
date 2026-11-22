"""Second synthetic set: change kinds the practice sample never had (measurement only)."""
import ast, json, random, sys
from pathlib import Path
sys.argv = [sys.argv[0]] + sys.argv[1:]
import importlib.util
spec = importlib.util.spec_from_file_location("m1", "/tmp/claude-0/work/tools/mutants.py")
OUT = Path(sys.argv[1]); N = int(sys.argv[2]); SEED = int(sys.argv[3])
rng = random.Random(SEED)
SRC = Path("/tmp/claude-0/work/sqlglot")
py_files = [p for p in (SRC / "sqlglot").rglob("*.py") if "integration" not in str(p)]
weights = [p.stat().st_size for p in py_files]
helpers = [SRC / "tests/helpers.py", SRC / "tests/dialects/test_dialect.py", SRC / "tests/test_optimizer.py", SRC / "tests/test_executor.py"]
OUT.mkdir(parents=True, exist_ok=True)

def rel(p): return p.relative_to(SRC).as_posix()

def diff(path, old, new):
    import difflib
    body = "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{path}", f"b/{path}", n=3))
    return f"diff --git a/{path} b/{path}\nindex 0000000..1111111 100644\n" + body if body else None

def parents(tree):
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            c._p = n

def chain(n):
    out = []
    p = getattr(n, "_p", None)
    while p is not None:
        out.append(p); p = getattr(p, "_p", None)
    return out

def mutate(p, kind):
    text = p.read_text(); lines = text.split("\n"); tree = ast.parse(text); parents(tree)
    cands = []
    for n in ast.walk(tree):
        ch = chain(n)
        infunc = any(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) for x in ch)
        if kind == "dup" and isinstance(n, (ast.Assign, ast.Expr, ast.AugAssign)) and infunc and n.lineno == n.end_lineno:
            cands.append(n)
        elif kind == "early_return" and isinstance(n, (ast.FunctionDef,)) and len(n.body) > 2 and n.body[0].lineno > n.lineno:
            cands.append(n)
        elif kind == "dictdel" and isinstance(n, ast.Dict) and not infunc and len(n.keys) > 3:
            cands.append(n)
        elif kind == "default" and isinstance(n, ast.arguments):
            for d in n.defaults + [x for x in n.kw_defaults if x is not None]:
                if isinstance(d, ast.Constant) and isinstance(d.value, (bool, int)) and d.lineno == d.end_lineno:
                    cands.append(d)
        elif kind == "module" and isinstance(n, ast.Constant) and not infunc and not any(isinstance(x, ast.ClassDef) for x in ch) \
                and isinstance(n.value, (str, int, bool)) and n.lineno == n.end_lineno and not isinstance(getattr(n, "_p", None), ast.Expr):
            cands.append(n)
    if not cands:
        return None
    n = rng.choice(cands)
    L = n.lineno - 1
    if kind == "dup":
        lines.insert(L, lines[L])
    elif kind == "early_return":
        b = n.body[0]
        if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant):
            b = n.body[1]
        ind = lines[b.lineno - 1][: len(lines[b.lineno - 1]) - len(lines[b.lineno - 1].lstrip())]
        lines.insert(b.lineno - 1, ind + rng.choice(["return None", "pass", "self = self" if n.args.args and n.args.args[0].arg == "self" else "pass"]))
    elif kind == "dictdel":
        ks = [(k, v) for k, v in zip(n.keys, n.values) if k is not None and k.lineno == v.end_lineno and lines[k.lineno - 1].rstrip().endswith(",")]
        ks = [kv for kv in ks if sum(1 for k2, v2 in zip(n.keys, n.values) if k2 is not None and k2.lineno == kv[0].lineno) == 1]
        if not ks:
            return None
        k, v = rng.choice(ks)
        del lines[k.lineno - 1]
    elif kind in ("default", "module"):
        line = lines[L]; seg = line[n.col_offset:n.end_col_offset]
        if isinstance(n.value, bool):
            rep = "False" if seg == "True" else "True"
        elif isinstance(n.value, int):
            if not seg.isdigit(): return None
            rep = str(int(seg) + 1)
        else:
            if len(seg) < 3 or seg[0] not in "'\"" or "\\" in seg: return None
            rep = seg[0] + seg[1:-1] + "x" + seg[0]
        lines[L] = line[:n.col_offset] + rep + line[n.end_col_offset:]
    new = "\n".join(lines)
    try:
        t2 = ast.parse(new)
    except SyntaxError:
        return None
    if ast.dump(t2) == ast.dump(tree):
        return None
    return rel(p), text, new, kind

KINDS = ["dup", "early_return", "dictdel", "default", "module", "helper"]
meta = {}; made = 0
while made < N:
    kind = rng.choice(KINDS)
    if kind == "helper":
        r = mutate(rng.choice(helpers), rng.choice(["dup", "default", "module", "early_return"]))
    else:
        r = mutate(rng.choices(py_files, weights)[0], kind)
    if not r: continue
    d = diff(r[0], r[1], r[2])
    if not d: continue
    mid = f"n{SEED}_{made:04d}"
    (OUT / f"{mid}.patch").write_text(d)
    meta[mid] = {"kind": kind, "sub": [r[3]], "files": [r[0]]}
    made += 1
json.dump(meta, open(OUT / "_meta.json", "w"), indent=1)
print("made", made)
