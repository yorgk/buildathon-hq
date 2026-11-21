"""Full-corpus inventory in batches that fit the local disk.

    python inventory_all.py manifest.tsv WORKDIR [--batch-gb 8]

For each batch: download (unique content only), run inventory.scan, delete. Appends to WORKDIR/inv.jsonl.
Resumable: finished batch numbers are recorded in WORKDIR/done.txt.
"""
import argparse, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inventory

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest"); ap.add_argument("work"); ap.add_argument("--batch-gb", type=float, default=8)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rows, seen_md5 = [], set()
    for line in open(a.manifest, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        p, b, m, u = line.rstrip("\n").split("\t")
        if m and m in seen_md5:
            continue
        if m:
            seen_md5.add(m)
        rows.append((p, int(b), m, u))
    rows.sort(key=lambda r: r[0])
    batches, cur, size = [], [], 0
    for r in rows:
        cur.append(r); size += r[1]
        if size >= a.batch_gb * 1e9:
            batches.append(cur); cur, size = [], 0
    if cur:
        batches.append(cur)
    done_path = os.path.join(a.work, "done.txt")
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
    print(f"{len(rows)} unique files in {len(batches)} batches", flush=True)
    for i, batch in enumerate(batches):
        if str(i) in done:
            continue
        lst = os.path.join(a.work, f"batch{i}.tsv")
        with open(lst, "w", encoding="utf-8") as f:
            f.writelines("\t".join(map(str, r)) + "\n" for r in batch)
        root = os.path.join(a.work, "batch")
        shutil.rmtree(root, ignore_errors=True)
        subprocess.run([sys.executable, "-I", os.path.join(HERE, "fetch.py"), lst, root, "--jobs", "24"], check=False)
        inventory.scan(root, os.path.join(a.work, "inv.jsonl"), procs=4, mode="a")
        shutil.rmtree(root, ignore_errors=True)
        with open(done_path, "a") as f:
            f.write(f"{i}\n")
        print(f"batch {i + 1}/{len(batches)} done", flush=True)


if __name__ == "__main__":
    main()
