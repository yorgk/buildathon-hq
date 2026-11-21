"""Upload an attempt folder (corpus/, code/, README.txt) to the team's Builders GCS folder.

    python upload_gcs.py SRC_DIR gs://builders-machina-submissions-1120/teams/<team-id>/attempt-N/ [--jobs 16]

Uses the GCS XML API with `Authorization: Bearer $MACHINA_UPLOAD_TOKEN` (the 1-hour token from the track
page). Skips objects already present with the same size, so re-running resumes.
"""
import argparse, concurrent.futures as cf, http.client, os, sys, urllib.parse, xml.etree.ElementTree as ET

HOST = "storage.googleapis.com"


def token():
    return os.environ.get("MACHINA_UPLOAD_TOKEN", "proxy-injected")


def q(key):
    return "/".join(urllib.parse.quote(p, safe="") for p in key.split("/"))


def existing(bucket, prefix):
    found, cont = {}, None
    conn = http.client.HTTPSConnection(HOST, timeout=60)
    while True:
        params = {"list-type": "2", "prefix": prefix}
        if cont:
            params["continuation-token"] = cont
        conn.request("GET", f"/{bucket}?{urllib.parse.urlencode(params)}", headers={"Authorization": f"Bearer {token()}"})
        r = conn.getresponse(); body = r.read()
        if r.status != 200:
            raise SystemExit(f"list failed {r.status}: {body[:300]!r}")
        ns = {"s": "http://doc.s3.amazonaws.com/2006-03-01"}
        root = ET.fromstring(body)
        for c in root.findall("s:Contents", ns):
            found[c.find("s:Key", ns).text] = int(c.find("s:Size", ns).text)
        cont_el = root.find("s:NextContinuationToken", ns)
        if cont_el is None:
            return found
        cont = cont_el.text


def put(bucket, key, path):
    size = os.path.getsize(path)
    for attempt in range(5):
        try:
            conn = http.client.HTTPSConnection(HOST, timeout=300)
            conn.putrequest("PUT", f"/{bucket}/{q(key)}")
            conn.putheader("Authorization", f"Bearer {token()}")
            conn.putheader("Content-Length", str(size))
            conn.putheader("Content-Type", "application/octet-stream")
            conn.endheaders()
            with open(path, "rb") as f:
                while chunk := f.read(1 << 20):
                    conn.send(chunk)
            r = conn.getresponse(); body = r.read()
            if r.status in (200, 201):
                return size
            if r.status in (401, 403):
                raise SystemExit(f"auth failed {r.status}: {body[:200]!r}")
        except (OSError, http.client.HTTPException):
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
            if have.get(key) != os.path.getsize(p):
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
