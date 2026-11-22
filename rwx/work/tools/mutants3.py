"""Third synthetic set: renames, decorators, registry entry edits (measurement only)."""
import ast, json, random, sys, difflib
from pathlib import Path
OUT = Path(sys.argv[1]); N = int(sys.argv[2]); SEED = int(sys.argv[3])
rng = random.Random(SEED)
SRC = Path("/tmp/claude-0/work/sqlglot")
py_files = [p for p in (SRC / "sqlglot").rglob("*.py") if "integration" not in str(p)]
weights = [p.stat().st_size for p in py_files]
OUT.mkdir(parents=True, exist_ok=True)
REG = {"KEYWORDS", "FUNCTIONS", "TRANSFORMS", "FUNCTION_PARSERS", "STATEMENT_PARSERS", "PROPERTY_PARSERS",
       "SINGLE_TOKENS", "TYPE_MAPPING", "PROPERTIES_LOCATION", "RANGE_PARSERS", "NO_PAREN_FUNCTIONS",
       "COLUMN_OPERATORS", "EXPRESSION_PARSERS", "CONSTRAINT_PARSERS", "TIME_MAPPING", "ANNOTATORS"}

def rel(p): return p.relative_to(SRC).as_posix()

def mutate(p, kind):
    text = p.read_text(); lines = text.split("\n"); tree = ast.parse(text)
    if kind == "rename":
        c = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
        fs = [f for cl in c for f in cl.body if isinstance(f, ast.FunctionDef) and not f.name.startswith("__")]
        if not fs: return None
        f = rng.choice(fs); L = f.lineno - 1
        if f"def {f.name}(" not in lines[L]: return None
        lines[L] = lines[L].replace(f"def {f.name}(", f"def {f.name}_old(", 1)
    elif kind == "decorator":
        ds = [d for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) for d in n.decorator_list
              if d.lineno == d.end_lineno and lines[d.lineno - 1].strip().startswith("@")]
        if not ds: return None
        d = rng.choice(ds); del lines[d.lineno - 1]
    elif kind == "registry":
        cands = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                    and n.targets[0].id in REG and isinstance(n.value, ast.Dict):
                for k, v in zip(n.value.keys, n.value.values):
                    if k is not None and k.lineno == v.end_lineno == k.end_lineno:
                        cands.append((k, v, n.value))
        if not cands: return None
        k, v, d = rng.choice(cands); L = k.lineno - 1; line = lines[L]
        op = rng.choice(["swapval", "key"])
        if op == "key" and isinstance(k, ast.Constant) and isinstance(k.value, str) and len(k.value) > 1:
            seg = line[k.col_offset:k.end_col_offset]
            if seg[0] not in "'\"": return None
            lines[L] = line[:k.col_offset] + seg[0] + k.value[:-1] + seg[0] + line[k.end_col_offset:]
        else:
            others = [v2 for k2, v2 in zip(d.keys, d.values) if v2 is not v and v2.lineno == v2.end_lineno and k2 is not None]
            if not others: return None
            o = rng.choice(others)
            src = lines[o.lineno - 1][o.col_offset:o.end_col_offset]
            if v.lineno != v.end_lineno: return None
            lines[L] = line[:v.col_offset] + src + line[v.end_col_offset:]
    new = "\n".join(lines)
    try:
        t2 = ast.parse(new)
    except SyntaxError:
        return None
    if ast.dump(t2) == ast.dump(tree): return None
    return rel(p), text, new, kind

meta = {}; made = 0
while made < N:
    kind = rng.choice(["rename", "decorator", "registry", "registry"])
    r = mutate(rng.choices(py_files, weights)[0], kind)
    if not r: continue
    body = "".join(difflib.unified_diff(r[1].splitlines(True), r[2].splitlines(True), f"a/{r[0]}", f"b/{r[0]}", n=3))
    mid = f"r{SEED}_{made:04d}"
    (OUT / f"{mid}.patch").write_text(f"diff --git a/{r[0]} b/{r[0]}\nindex 0000000..1111111 100644\n" + body)
    meta[mid] = {"kind": kind, "sub": [kind], "files": [r[0]]}; made += 1
json.dump(meta, open(OUT / "_meta.json", "w"), indent=1); print("made", made)
