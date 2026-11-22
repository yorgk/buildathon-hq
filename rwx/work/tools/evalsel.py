"""Run the selector locally on a patch dir + labels and score it (misses, cost, CPU)."""
import json, os, subprocess, sys, time, resource
sys.path.insert(0, "/home/user/blast-radius")
tests_path, commits_dir, answers = sys.argv[1], sys.argv[2], sys.argv[3]
env = dict(os.environ, BR_SRC="/tmp/claude-0/work/sqlglot")
import tempfile
d = tempfile.mkdtemp()
os.symlink(os.path.abspath(commits_dir), d + "/commits"); os.symlink(os.path.abspath(tests_path), d + "/tests.json")
env["BR_DATA"] = d
t0 = time.time()
p = subprocess.run([sys.executable, "/home/user/blast-radius/selector.py"], env=env, capture_output=True, text=True)
ru = resource.getrusage(resource.RUSAGE_CHILDREN)
cpu = ru.ru_utime + ru.ru_stime
tests = json.load(open(tests_path))["tests"]
dur = {t["number"]: int(t["seconds"] * 1000 + 0.5) for t in tests}
A = json.load(open(answers))["commits"]
tot = 0; misses = []
rows = []
for line in p.stdout.splitlines():
    o = json.loads(line)
    w = o["workers"]
    cost = (max(sum(dur[n] for n in b) for b in w) + 2000 * len(w)) if w else 0
    sel = {n for b in w for n in b}
    a = A[o["commit"]]
    miss = [n for n in a["failing"] if n not in sel]
    if miss:
        misses.append((o["commit"], a.get("kind"), miss))
    ideal_sel = a["failing"]
    tot += cost + (300000 if miss else 0)
    rows.append((o["commit"], a.get("kind"), len(sel), cost / 1000, len(a["failing"]), "MISS" if miss else ""))
if "-v" in sys.argv:
    for r in rows: print(*r)
print(f"simulated={tot/1000:.1f}s misses={len(misses)} cpu={cpu:.2f}s n={len(rows)}")
for m in misses: print("  MISS", m)
if p.returncode or "-e" in sys.argv:
    print(p.stderr[-3000:])
