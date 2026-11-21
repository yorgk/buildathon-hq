"""labels/<set>/*.json + mut/_meta.json -> answers.json + commits dir with only labeled patches."""
import json, glob, os, sys, shutil
patch_dir, label_dir, out_dir = sys.argv[1:4]
tests = json.load(open("/home/user/blast-radius/sample/tests.json"))["tests"]
num = {t["id"]: t["number"] for t in tests}
files = {}
for t in tests:
    files.setdefault(t["file"], []).append(t["number"])
meta = json.load(open(os.path.join(patch_dir, "_meta.json"))) if os.path.exists(os.path.join(patch_dir, "_meta.json")) else {}
os.makedirs(out_dir + "/commits", exist_ok=True)
ans = {}
for f in glob.glob(label_dir + "/*.json"):
    cid = os.path.basename(f)[:-5]
    d = json.load(open(f))
    if "failed" not in d:
        continue
    fail = set()
    for x in d["failed"]:
        if x in num:
            fail.add(num[x])
        else:
            # collection error of a module: all its tests fail
            for fn, ns in files.items():
                if x == fn or x.startswith(fn):
                    fail.update(ns)
    for x in d.get("collerr", []):
        for fn, ns in files.items():
            if x == fn:
                fail.update(ns)
    ans[cid] = {"failing": sorted(fail), "kind": meta.get(cid, {}).get("kind", "?") + ":" + ",".join(meta.get(cid, {}).get("sub", []))}
    shutil.copy(os.path.join(patch_dir, cid + ".patch"), out_dir + "/commits/")
json.dump({"commits": ans}, open(out_dir + "/answers.json", "w"))
print(len(ans), "labeled;", sum(1 for a in ans.values() if a["failing"]), "break something")
