"""Upload an attempt folder (corpus/, code/, README.txt) to the team's Builders GCS folder.

    python upload_gcs.py SRC_DIR gs://builders-machina-submissions-1120/teams/<team-id>/attempt-N/ [--jobs 16]

Uses the GCS XML API with `Authorization: Bearer $MACHINA_UPLOAD_TOKEN` (the 1-hour token from the track
page). Skips objects already present with the same size, so re-running resumes.
"""
import argparse, concurrent.futures as cf, os, sys, urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET

HOST = "storage.googleapis.com"


def token():
    return os.environ.get("MACHINA_UPLOAD_TOKEN", "proxy-injected")


def q(key):
    return "/".join(urllib.parse.quote(p, safe="") for p in key.split("/"))


def _req(method, url, data=None, headers=None):
    h = {"Authorization": f"Bearer {token()}"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:   # honours HTTPS_PROXY
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def existing(bucket, prefix):
    found, cont = {}, None
    ns = {"s": "http://doc.s3.amazonaws.com/2006-03-01"}
    while True:
        params = {"list-type": "2", "prefix": prefix, "max-keys": "1000"}
        if cont:
            params["continuation-token"] = cont
        st, body = _req("GET", f"https://{HOST}/{bucket}/?{urllib.parse.urlencode(params)}")
        if st != 200:
            raise SystemExit(f"list failed {st}: {body[:300]!r}")
        root = ET.fromstring(body)
        for c in root.findall("s:Contents", ns):
            et = (c.find("s:ETag", ns).text or "").strip('"').lower() if c.find("s:ETag", ns) is not None else ""
            found[c.find("s:Key", ns).text] = (int(c.find("s:Size", ns).text), et)
        cont_el = root.find("s:NextContinuationToken", ns)
        if cont_el is None or not cont_el.text:
            return found
        cont = cont_el.text


def _md5(path):
    import hashlib
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def put(bucket, key, path):
    size = os.path.getsize(path)
    for attempt in range(5):
        try:
            with open(path, "rb") as f:
                st, body = _req("PUT", f"https://{HOST}/{bucket}/{q(key)}", data=f,
                                headers={"Content-Length": str(size), "Content-Type": "application/octet-stream"})
            if st in (200, 201):
                return size
            if st in (401, 403):
                raise SystemExit(f"auth failed {st}: {body[:200]!r}")
        except (OSError, urllib.error.URLError):
            pass
    raise IOError(f"upload failed: {key}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dest"); ap.add_argument("--jobs", type=int, default=16)
    a = ap.parse_args()
    bucket, prefix = a.dest[len("gs://"):].split("/", 1)
    prefix = prefix.rstrip("/") + "/"
    have = existing(bucket, prefix)
    todo = []
    for dp, _, fs in os.walk(a.src):
        for fn in fs:
            p = os.path.join(dp, fn)
            key = prefix + os.path.relpath(p, a.src).replace(os.sep, "/")
            size = os.path.getsize(p)
            prev = have.get(key)
            if prev is None or prev[0] != size or (prev[1] and len(prev[1]) == 32 and prev[1] != _md5(p)):
                todo.append((key, p))
    print(f"{len(have)} already there, {len(todo)} to upload", flush=True)
    sent = done = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in cf.as_completed([ex.submit(put, bucket, k, p) for k, p in todo]):
            sent += f.result(); done += 1
            if done % 500 == 0:
                print(f"{done}/{len(todo)} files, {sent/1e9:.2f} GB", flush=True)
    print(f"done: {done} files, {sent/1e9:.2f} GB")


if __name__ == "__main__":
    main()
