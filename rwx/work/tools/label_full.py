"""label_full.py SQLGLOT_DIR PATCH_DIR OUT_DIR PYTHON SHARD NSHARDS
Full-suite ground truth for each patch (index % NSHARDS == SHARD): copy the pinned sqlglot checkout,
git apply the patch, run every test with pytest -n 4 and record failures/collection errors to
OUT_DIR/<id>.json. Resumable (skips existing outputs). Measurement only."""
import glob, json, os, shutil, subprocess, sys, tempfile
sg, pd, od, py, shard, nsh = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6])
os.makedirs(od, exist_ok=True)
brfail = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brfail.py")
tmp = os.environ.get("LABEL_TMP", "/tmp")
for i, p in enumerate(sorted(glob.glob(pd + "/*.patch"))):
    if i % nsh != shard:
        continue
    cid = os.path.basename(p)[:-6]; out = f"{od}/{cid}.json"
    if os.path.exists(out):
        continue
    W = tempfile.mkdtemp(dir=tmp); shutil.rmtree(W)
    shutil.copytree(sg, W, ignore=shutil.ignore_patterns("__pycache__", ".git", "sqlglot-integration-tests"))
    r = subprocess.run(["git", "apply", os.path.abspath(p)], cwd=W, capture_output=True, text=True)
    if r.returncode:
        json.dump({"apply_failed": r.stderr[-300:]}, open(out, "w")); shutil.rmtree(W); continue
    shutil.copy(brfail, W)
    env = dict(os.environ, PYTHONPATH=W, SKIP_INTEGRATION="0", BRFAIL_OUT=f"{W}/res.json")
    t = subprocess.run([py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "brfail", "--timeout", "300",
                        "-n", "4", "tests"], cwd=W, env=env, capture_output=True, text=True)
    try:
        res = json.load(open(f"{W}/res.json"))
    except Exception:
        res = {"run_failed": True, "tail": t.stdout[-500:]}
    res["ntests"] = -1
    json.dump(res, open(out, "w"))
    print(cid, len(res.get("failed", [])), res.get("collerr"), flush=True)
    shutil.rmtree(W, ignore_errors=True)
