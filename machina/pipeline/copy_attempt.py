"""Server-side copy of one attempt folder to another in the team's Builders bucket (no download/upload), so a new
attempt = previous attempt + only the files that changed.

    python copy_attempt.py attempt-13 attempt-14 [--skip-list keys.txt] [--jobs 64]
"""
import argparse, concurrent.futures as cf, sys, urllib.error, urllib.parse, urllib.request, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from upload_gcs import existing, q, HOST

BUCKET = "builders-machina-submissions-1120"
TEAM = "teams/32d5aa54-840a-4823-b563-a617a24228a3/"


def copy(src, dst):
    for _ in range(5):
        req = urllib.request.Request(f"https://{HOST}/{BUCKET}/{q(dst)}", method="PUT", data=b"",
                                     headers={"Authorization": "Bearer proxy-injected", "Content-Length": "0",
                                              "x-goog-copy-source": f"/{BUCKET}/{q(src)}"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                if r.status in (200, 201):
                    return 1
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise SystemExit(f"auth failed {e.code}")
        except OSError:
            pass
    raise IOError("copy failed " + src)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst"); ap.add_argument("--skip-list"); ap.add_argument("--jobs", type=int, default=64)
    a = ap.parse_args()
    sp, dp = TEAM + a.src.strip("/") + "/corpus/", TEAM + a.dst.strip("/") + "/corpus/"
    skip = set(open(a.skip_list, encoding="utf-8").read().splitlines()) if a.skip_list else set()
    src = existing(BUCKET, sp); have = existing(BUCKET, dp)
    todo = [k for k in src if k[len(sp):] not in skip and (dp + k[len(sp):]) not in have]
    print(f"{len(src)} in source, {len(have)} already in dest, {len(todo)} to copy", flush=True)
    done = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for f in cf.as_completed([ex.submit(copy, k, dp + k[len(sp):]) for k in todo]):
            f.result(); done += 1
            if done % 10000 == 0:
                print(done, flush=True)
    print("copied", done)


if __name__ == "__main__":
    main()
