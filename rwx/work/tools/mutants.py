"""Generate synthetic patches against the pinned sqlglot checkout (measurement only)."""
import ast, difflib, json, os, random, re, sys
from pathlib import Path

SRC = Path("/tmp/claude-0/work/sqlglot")
OUT = Path(sys.argv[1])
N = int(sys.argv[2])
SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
rng = random.Random(SEED)
OUT.mkdir(parents=True, exist_ok=True)

py_files = [p for p in (SRC / "sqlglot").rglob("*.py") if "integration" not in str(p)]
weights = [p.stat().st_size for p in py_files]
test_files = [p for p in (SRC / "tests").rglob("test_*.py")]
fixtures = [p for p in (SRC / "tests/fixtures").rglob("*") if p.is_file() and p.suffix in (".sql", ".json")]


def rel(p):
    return p.relative_to(SRC).as_posix()


def diff(path, old, new):
    a = old.splitlines(keepends=True)
    b = new.splitlines(keepends=True)
    d = difflib.unified_diff(a, b, f"a/{path}", f"b/{path}", n=3)
    body = "".join(d)
    if not body:
        return None
    return f"diff --git a/{path} b/{path}\nindex 0000000..1111111 100644\n" + body


SWAPS = {
    ast.Eq: ("==", "!="), ast.NotEq: ("!=", "=="), ast.Lt: ("<", "<="), ast.LtE: ("<=", "<"),
    ast.Gt: (">", ">="), ast.GtE: (">=", ">"), ast.Is: (" is ", " is not "),
    ast.IsNot: (" is not ", " is "), ast.In: (" in ", " not in "), ast.NotIn: (" not in ", " in "),
}


def code_mutant(path_obj, kind_hint=None):
    text = path_obj.read_text()
    lines = text.split("\n")
    tree = ast.parse(text)
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            c._p = n
    cands = []
    for n in ast.walk(tree):
        if not hasattr(n, "lineno") or n.lineno != getattr(n, "end_lineno", None):
            if isinstance(n, ast.stmt) and hasattr(n, "lineno") and n.lineno == n.end_lineno:
                pass
            elif not isinstance(n, (ast.BoolOp,)):
                continue
        in_class_body = False
        p = getattr(n, "_p", None)
        chain = []
        while p is not None:
            chain.append(p)
            p = getattr(p, "_p", None)
        infunc = any(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) for x in chain)
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in SWAPS:
            cands.append(("cmp", n, infunc))
        elif isinstance(n, ast.BoolOp) and n.lineno == n.end_lineno or (isinstance(n, ast.BoolOp) and infunc):
            cands.append(("bool", n, infunc))
        elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not) and n.lineno == n.end_lineno:
            cands.append(("not", n, infunc))
        elif isinstance(n, ast.Constant) and n.lineno == n.end_lineno:
            if isinstance(n.value, bool):
                cands.append(("bool_const", n, infunc))
            elif isinstance(n.value, int) and not isinstance(n.value, bool):
                cands.append(("int", n, infunc))
            elif isinstance(n.value, str) and 1 <= len(n.value) <= 40 and not isinstance(getattr(n, "_p", None), ast.Expr):
                cands.append(("str", n, infunc))
        elif isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Sub)) and n.lineno == n.end_lineno:
            cands.append(("arith", n, infunc))
        elif isinstance(n, (ast.Return, ast.Assign, ast.Expr, ast.AugAssign)) and n.lineno == n.end_lineno and infunc:
            if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)):
                cands.append(("delete", n, infunc))
    if not cands:
        return None
    if kind_hint == "table":
        tc = [c for c in cands if not c[2] and c[0] in ("str", "bool_const", "int")]
        if tc:
            cands = tc
    elif kind_hint == "func":
        fc = [c for c in cands if c[2]]
        if fc:
            cands = fc
    groups = {}
    for c in cands:
        groups.setdefault(c[0], []).append(c)
    for _ in range(30):
        kind, n, infunc = rng.choice(groups[rng.choice(sorted(groups))])
        L = n.lineno - 1
        line = lines[L]
        new = None
        if kind == "cmp":
            a, b = SWAPS[type(n.ops[0])]
            seg_start = n.left.end_col_offset
            seg_end = n.comparators[0].col_offset
            seg = line[seg_start:seg_end]
            if a.strip() in seg:
                seg2 = seg.replace(a.strip(), b.strip(), 1) if a.strip() not in ("is", "in") else seg.replace(a, b, 1)
                if seg2 != seg:
                    new = line[:seg_start] + seg2 + line[seg_end:]
        elif kind == "bool":
            if n.lineno != n.values[1].lineno and n.values[0].end_lineno != n.values[1].lineno:
                continue
            i = rng.randrange(len(n.values) - 1)
            v0, v1 = n.values[i], n.values[i + 1]
            if v0.end_lineno != v1.lineno:
                # operator at start of next line
                L = v1.lineno - 1
                line = lines[L]
                seg = line[: v1.col_offset]
                op = "and" if isinstance(n.op, ast.And) else "or"
                if seg.strip() == op:
                    new = seg.replace(op, "or" if op == "and" else "and") + line[v1.col_offset:]
            else:
                L = v0.end_lineno - 1
                line = lines[L]
                seg = line[v0.end_col_offset: v1.col_offset]
                op = "and" if isinstance(n.op, ast.And) else "or"
                if op in seg:
                    new = line[: v0.end_col_offset] + seg.replace(op, "or" if op == "and" else "and") + line[v1.col_offset:]
        elif kind == "not":
            seg = line[n.col_offset: n.operand.col_offset]
            if seg.strip() == "not":
                new = line[: n.col_offset] + line[n.operand.col_offset:]
        elif kind == "bool_const":
            seg = line[n.col_offset: n.end_col_offset]
            new = line[: n.col_offset] + ("False" if seg == "True" else "True") + line[n.end_col_offset:]
        elif kind == "int":
            seg = line[n.col_offset: n.end_col_offset]
            if not seg.isdigit():
                continue
            v = int(seg)
            nv = v + rng.choice([1, -1]) if v > 0 else v + 1
            new = line[: n.col_offset] + str(nv) + line[n.end_col_offset:]
        elif kind == "str":
            seg = line[n.col_offset: n.end_col_offset]
            if len(seg) < 3 or seg[0] not in "'\"" or seg[-1] != seg[0]:
                continue
            inner = seg[1:-1]
            if "\\" in inner:
                continue
            ops = []
            if len(inner) >= 2:
                ops.append(inner[:-1])
            ops.append(inner + ("X" if inner.isupper() else "x"))
            if inner.isalpha():
                ops.append(inner.swapcase())
            ni = rng.choice(ops)
            new = line[: n.col_offset] + seg[0] + ni + seg[0] + line[n.end_col_offset:]
        elif kind == "arith":
            seg = line[n.left.end_col_offset: n.right.col_offset]
            a = "+" if isinstance(n.op, ast.Add) else "-"
            if seg.strip() == a:
                new = line[: n.left.end_col_offset] + seg.replace(a, "-" if a == "+" else "+") + line[n.right.col_offset:]
        elif kind == "delete":
            parent = n._p
            block = None
            for f in ("body", "orelse", "finalbody"):
                b = getattr(parent, f, None)
                if isinstance(b, list) and n in b:
                    block = b
            if block is None:
                continue
            indent = line[: len(line) - len(line.lstrip())]
            new = indent + "pass" if len(block) == 1 else None
            if new is None:
                nl = lines[:L] + lines[L + 1:]
                newtext = "\n".join(nl)
                try:
                    ast.parse(newtext)
                except SyntaxError:
                    continue
                return rel(path_obj), text, newtext, f"delete:{'func' if infunc else 'cls'}"
        if new is None or new == line:
            continue
        nl = lines[:]
        nl[L] = new
        newtext = "\n".join(nl)
        try:
            t2 = ast.parse(newtext)
        except SyntaxError:
            continue
        if ast.dump(t2) == ast.dump(tree):
            continue
        return rel(path_obj), text, newtext, f"{kind}:{'func' if infunc else 'cls'}"
    return None


def fixture_mutant():
    for _ in range(50):
        p = rng.choice(fixtures)
        text = p.read_text()
        lines = text.split("\n")
        idx = [i for i, l in enumerate(lines) if l.strip() and not l.startswith(("#", "--"))]
        if not idx:
            continue
        i = rng.choice(idx)
        l = lines[i]
        words = l.split(" ")
        op = rng.choice(["dropword", "dupword", "char", "dropchar"])
        if op == "dropword" and len(words) > 2:
            j = rng.randrange(len(words))
            nl = " ".join(words[:j] + words[j + 1:])
        elif op == "dupword" and len(words) > 1:
            j = rng.randrange(len(words))
            nl = " ".join(words[: j + 1] + [words[j]] + words[j + 1:])
        elif op == "char" and len(l) > 3:
            j = rng.randrange(len(l))
            nl = l[:j] + rng.choice("xa1 (,") + l[j + 1:]
        else:
            j = rng.randrange(len(l))
            nl = l[:j] + l[j + 1:]
        if nl == l:
            continue
        lines[i] = nl
        return rel(p), text, "\n".join(lines), "fixture"
    return None


def comment_mutant():
    p = rng.choices(py_files, weights)[0]
    text = p.read_text()
    lines = text.split("\n")
    tree = ast.parse(text)
    stmts = [n for n in ast.walk(tree) if isinstance(n, ast.stmt)]
    n = rng.choice(stmts)
    L = n.lineno - 1
    line = lines[L]
    indent = line[: len(line) - len(line.lstrip())]
    c = rng.choice(["# Cheap check first", "# Kept for backwards compatibility", "# TODO: revisit",
                    "# Mirrors the behavior of the reference implementation", "# noqa"])
    if rng.random() < 0.3 and not line.rstrip().endswith((":", ",", "(", "\\")):
        lines[L] = line + "  " + c
    else:
        lines.insert(L, indent + c)
    new = "\n".join(lines)
    try:
        ast.parse(new)
    except SyntaxError:
        return None
    return rel(p), text, new, "comment"


def test_mutant():
    for _ in range(50):
        p = rng.choice(test_files)
        text = p.read_text()
        tree = ast.parse(text)
        lines = text.split("\n")
        strs = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and n.lineno == n.end_lineno and 3 < len(n.value) < 200]
        if not strs:
            continue
        n = rng.choice(strs)
        L = n.lineno - 1
        line = lines[L]
        seg = line[n.col_offset: n.end_col_offset]
        if seg[:1] not in "'\"" or seg[-1:] != seg[:1] or "\\" in seg:
            continue
        inner = seg[1:-1]
        words = inner.split(" ")
        if len(words) > 1:
            j = rng.randrange(len(words))
            inner2 = " ".join(words[:j] + words[j + 1:])
        else:
            inner2 = inner + "x"
        lines[L] = line[: n.col_offset] + seg[0] + inner2 + seg[0] + line[n.end_col_offset:]
        new = "\n".join(lines)
        try:
            ast.parse(new)
        except SyntaxError:
            continue
        return rel(p), text, new, "test"
    return None


def one(kind):
    if kind == "code":
        return code_mutant(rng.choices(py_files, weights)[0])
    if kind == "table":
        return code_mutant(rng.choices(py_files, weights)[0], "table")
    if kind == "func":
        return code_mutant(rng.choices(py_files, weights)[0], "func")
    if kind == "fixture":
        return fixture_mutant()
    if kind == "comment":
        return comment_mutant()
    if kind == "test":
        return test_mutant()


KINDS = ["func"] * 5 + ["table"] * 3 + ["fixture"] * 2 + ["comment"] * 1 + ["test"] * 1 + ["multi"] * 2
meta = {}
made = 0
while made < N:
    kind = rng.choice(KINDS)
    parts = []
    if kind == "multi":
        k = rng.choice([2, 2, 3])
        used = set()
        for _ in range(k):
            r = one(rng.choice(["func", "table", "fixture", "comment", "comment"]))
            if r and r[0] not in used:
                used.add(r[0])
                parts.append(r)
        if len(parts) < 2:
            continue
    else:
        r = one(kind)
        if not r:
            continue
        parts.append(r)
    body = ""
    for path, old, new, sub in parts:
        d = diff(path, old, new)
        if d is None:
            break
        body += d
    else:
        mid = f"m{SEED}_{made:04d}"
        (OUT / f"{mid}.patch").write_text(body)
        meta[mid] = {"kind": kind, "sub": [p[3] for p in parts], "files": [p[0] for p in parts]}
        made += 1
json.dump(meta, open(OUT / "_meta.json", "w"), indent=1)
print("made", made)
