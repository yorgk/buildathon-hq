"""Download corpus files listed in a manifest-format TSV (path, bytes, md5, url path).

    python fetch.py LIST.tsv DEST_DIR [--jobs 16]

Skips files already complete (same size). URL paths in the manifest are already percent-encoded.
"""
import argparse, concurrent.futures as cf, os, sys, urllib.request

BASE = "https://machina-input.joinbuilders.org/"


def rows(path):
    for line in open(path, encoding="utf-8"):
        if line.startswith("#") or not line.strip():
            continue
        p, b, m, u = line.rstrip("\n").split("\t")
        yield p, int(b), m, u


def get(dest, row):
    p, b, _, u = row
    out = os.path.join(dest, p)
    if os.path.exists(out) and os.path.getsize(out) == b:
        return 0
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + ".part"
    with urllib.request.urlopen(BASE + u, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    if os.path.getsize(tmp) != b:
        raise IOError(f"size mismatch {p}")
    os.replace(tmp, out)
    return b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("list"); ap.add_argument("dest"); ap.add_argument("--jobs", type=int, default=16)
    a = ap.parse_args()
    todo = list(rows(a.list))
    done = err = got = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(get, a.dest, r): r for r in todo}
        for f in cf.as_completed(futs):
            try:
                got += f.result(); done += 1
            except Exception as e:
                err += 1; print("ERR", futs[f][0], e, file=sys.stderr)
    print(f"ok {done} err {err} bytes {got}")


if __name__ == "__main__":
    main()
