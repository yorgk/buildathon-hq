"""Build and upload one full attempt, batch by batch.

    python run_attempt.py --manifest manifest.tsv --identities identities.json --work WORK \
        --dest gs://builders-machina-submissions-1120/teams/<team>/attempt-N/ [--cache FOCUS_DIR] [--batch-gb 10]

Per file: PDF -> pdfproc; OLE -> oleproc; zip-like -> recurse and repack; text formats -> identity text
replacement; everything else -> same-length byte replacement of identity variants. Every path segment is
passed through the identity mapping. Any per-file failure falls back to a byte-level pass (or a plain copy)
and is recorded for README.txt, so one bad file never stops the run.
"""
import argparse, collections, io, json, os, re, shutil, subprocess, sys, tarfile, time, zipfile
import multiprocessing as mp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from identities import Registry  # noqa: E402

OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
TEXT_EXT = {".step", ".stp", ".p21", ".iges", ".igs", ".dxf", ".sat", ".sab", ".obj", ".mtl", ".svg", ".wrl",
            ".vrml", ".txt", ".md", ".xml", ".json", ".csv", ".html", ".htm", ".ini", ".cfg", ".yaml", ".yml",
            ".scad", ".kicad_pcb", ".kicad_sch", ".kicad_pro", ".sch", ".brd", ".gcode", ".ply", ".x_t", ".urdf",
            ".sdf", ".dae", ".asc", ".tex", ".rst", ".py", ".ino", ".c", ".h", ".cpp", ".js", ".ts", ".m", ".bat",
            ".sh", ".log", ".lst", ".nc", ".ngc", ".tap", ".fcmacro", ".3dm.txt", ".prj", ".rels", ".model", ".config"}
ZIP_EXT = {".zip", ".3mf", ".fcstd", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".jar", ".kmz", ".f3z"}
TAR_EXT = (".tar", ".tar.gz", ".tgz")

REG = None
REG_PATH = None          # paths use this registry (default: --identities); content of non-PDF files uses REG
REG_PDF = None           # PDFs use the full registry (incl. part numbers + project/org names); see --identities-pdf
PATS = None
PROTECTED = set()        # (dir, stem.lower()) whose basenames must not change (native CAD + same-stem siblings)
NATIVE_REF = {".sldprt", ".sldasm", ".slddrw", ".slddrt", ".ipt", ".iam", ".idw", ".ipn", ".par", ".psm", ".asm",
              ".dft", ".pwd", ".prt", ".drw", ".1", ".2", ".3", ".f3d", ".f3z", ".catpart", ".catproduct", ".catdrawing",
              ".3dm", ".x_t", ".x_b"}


def _stem(base):
    b = base.lower()
    m = re.match(r"^(.*?)(\.(?:prt|asm|drw)\.\d+)$", b)        # Creo: part.prt.1
    return m.group(1) if m else os.path.splitext(b)[0]


def _proj(d):
    return "/".join(d.split("/")[:3])


def build_protected(rel_paths):
    """Stems of referenced native CAD files, per project (drawings and models often sit in different folders)."""
    prot = set()
    for p in rel_paths:
        d, b = os.path.split(p)
        if os.path.splitext(b)[1].lower() in NATIVE_REF or re.search(r"\.(prt|asm|drw)\.\d+$", b.lower()):
            prot.add((_proj(d), _stem(b)))
    return prot


def init_worker(ident_path, protected=None, pdf_ident_path=None, path_ident_path=None):
    global REG, REG_PDF, REG_PATH, PATS, PROTECTED
    if protected is not None:
        PROTECTED = protected
    from oleproc import _variants
    REG = Registry.load(ident_path)
    REG.compiled()
    PATS = _variants(REG)
    if pdf_ident_path:
        REG_PDF = Registry.load(pdf_ident_path)
        REG_PDF.compiled()
    else:
        REG_PDF = REG
    if path_ident_path:
        REG_PATH = Registry.load(path_ident_path)
        REG_PATH.compiled()
    else:
        REG_PATH = REG


def map_path(rel):
    """Map identity tokens in folder names; keep basenames of referenced native CAD files (and their same-stem
    siblings in the folder) so drawing->model links and internal references keep working."""
    d, b = os.path.split(rel)
    nd = "/".join(REG_PATH.replace_text(seg) for seg in d.split("/")) if d else d
    nb = b if (_proj(d), _stem(b)) in PROTECTED else REG_PATH.replace_text(b)
    return f"{nd}/{nb}" if nd else nb


def text_bytes(data):
    for enc in ("utf-8", "latin-1"):
        try:
            s = data.decode(enc)
            return REG.replace_text(s).encode(enc), enc
        except UnicodeDecodeError:
            continue
    return data, None


def process_bytes(name, data, depth=0):
    """Return de-identified bytes for an in-memory file (used inside archives)."""
    ext = os.path.splitext(name)[1].lower()
    from oleproc import rewrite_bytes
    if data[:8] == OLE_MAGIC or ext == ".pdf" or (data[:2] == b"PK" and depth < 3):
        tmp_in = f"/tmp/mx_{os.getpid()}_{depth}_in{ext or '.bin'}"
        tmp_out = f"/tmp/mx_{os.getpid()}_{depth}_out{ext or '.bin'}"
        open(tmp_in, "wb").write(data)
        try:
            process_file(tmp_in, tmp_out, depth + 1)
            return open(tmp_out, "rb").read()
        finally:
            for t in (tmp_in, tmp_out):
                if os.path.exists(t):
                    os.remove(t)
    if ext in TEXT_EXT:
        return text_bytes(data)[0]
    return rewrite_bytes(data, PATS, REG)[0]


def process_zip(src, dst, depth):
    from oleproc import rewrite_bytes
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zout:
        for info in zin.infolist():
            newname = "/".join(REG_PATH.replace_text(s) for s in info.filename.split("/"))
            if not info.is_dir() and info.file_size > BIG:        # huge member: stream in chunks, never whole
                zi = zipfile.ZipInfo(newname, date_time=info.date_time)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zi.external_attr = info.external_attr
                with zin.open(info) as fin, zout.open(zi, "w", force_zip64=True) as fout:
                    while chunk := fin.read(WINDOW):
                        fout.write(rewrite_bytes(chunk, PATS, REG)[0])
                continue
            data = zin.read(info)
            if not info.is_dir():
                try:
                    data = process_bytes(info.filename, data, depth)
                except Exception:              # one bad member (e.g. broken PDF) must not leave the whole archive raw
                    from oleproc import rewrite_bytes as _rb
                    data = _rb(data, PATS, REG)[0]
            zi = zipfile.ZipInfo(newname, date_time=info.date_time)
            zi.compress_type = info.compress_type if info.compress_type in (0, 8) else zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            zout.writestr(zi, data)


def process_tar(src, dst, depth):
    mode = "r:gz" if src.lower().endswith(("gz", "tgz")) else "r:*"
    wmode = "w:gz" if src.lower().endswith(("gz", "tgz")) else "w"
    with tarfile.open(src, mode) as tin, tarfile.open(dst, wmode) as tout:
        for m in tin.getmembers():
            m2 = tarfile.TarInfo("/".join(REG_PATH.replace_text(s) for s in m.name.split("/")))
            m2.mode, m2.mtime, m2.type = m.mode, m.mtime, m.type
            if m.isfile():
                raw = tin.extractfile(m).read()
                try:
                    data = process_bytes(m.name, raw, depth)
                except Exception:
                    from oleproc import rewrite_bytes as _rb
                    data = _rb(raw, PATS, REG)[0]
                m2.size = len(data)
                tout.addfile(m2, io.BytesIO(data))
            elif m.isdir():
                tout.addfile(m2)


def process_file(src, dst, depth=0):
    from oleproc import process_ole, rewrite_bytes
    from pdfproc import process_pdf
    ext = os.path.splitext(src)[1].lower()
    size = os.path.getsize(src)
    if size == 0:
        shutil.copyfile(src, dst); return "empty"
    with open(src, "rb") as f:
        magic = f.read(8)
    if magic == OLE_MAGIC:
        process_ole(src, dst, REG, PATS); return "ole"
    if magic[:5] == b"%PDF-" or ext == ".pdf":
        process_pdf(src, dst, REG_PDF); return "pdf"
    if magic[:2] == b"PK" and (ext in ZIP_EXT or depth > 0):
        process_zip(src, dst, depth); return "zip"
    if src.lower().endswith(TAR_EXT):
        process_tar(src, dst, depth); return "tar"
    if size > BIG:
        return process_big(src, dst)
    data = open(src, "rb").read()
    if ext in TEXT_EXT:
        out, enc = text_bytes(data)
        if enc:
            open(dst, "wb").write(out); return "text"
    out, hits = rewrite_bytes(data, PATS, REG)
    open(dst, "wb").write(out)
    return "bytes"


BIG = 200_000_000
WINDOW = 64 << 20
OVERLAP = 1024


def process_big(src, dst):
    """Huge files: same-length replacement in overlapping 64 MB windows, never the whole file in memory."""
    from oleproc import rewrite_bytes
    shutil.copyfile(src, dst)
    size = os.path.getsize(dst)
    with open(dst, "r+b") as f:
        pos = 0
        while pos < size:
            f.seek(pos)
            chunk = f.read(WINDOW + OVERLAP)
            new, hits = rewrite_bytes(chunk, PATS, REG)
            if hits:
                f.seek(pos); f.write(new)
            pos += WINDOW
    return "big-stream"


def job(args):
    src, rel, out_root = args
    kill = os.environ.get("MACHINA_TEST_KILL")
    if kill and kill in rel:                     # test hook: simulate an OOM kill of this worker
        os.kill(os.getpid(), 9)
    out_rel = map_path(rel)
    dst = os.path.join(out_root, out_rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        kind = process_file(src, dst)
        return rel, out_rel, kind, None
    except Exception as e:
        try:
            from oleproc import rewrite_bytes
            data = open(src, "rb").read()
            open(dst, "wb").write(rewrite_bytes(data, PATS, REG)[0])
            return rel, out_rel, "fallback-bytes", f"{type(e).__name__}: {str(e)[:120]}"
        except Exception as e2:
            shutil.copyfile(src, dst)
            return rel, out_rel, "fallback-copy", f"{type(e2).__name__}: {str(e2)[:120]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True); ap.add_argument("--identities", required=True)
    ap.add_argument("--identities-pdf", default=None, help="registry for PDF content (superset of --identities)")
    ap.add_argument("--identities-path", default=None, help="registry for file/folder/member names (default --identities)")
    ap.add_argument("--work", required=True); ap.add_argument("--dest", required=True)
    ap.add_argument("--cache", default=None); ap.add_argument("--batch-gb", type=float, default=10)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--only", default="", help="batch indexes to run, e.g. 7-13 (for splitting across machines)")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    rows = [l.rstrip("\n").split("\t") for l in open(a.manifest, encoding="utf-8") if not l.startswith("#") and l.strip()]
    rows.sort(key=lambda r: r[0])
    if a.limit:
        rows = rows[: a.limit]
    batches, cur, size = [], [], 0
    for r in rows:
        cur.append(r); size += int(r[1])
        if size >= a.batch_gb * 1e9:
            batches.append(cur); cur, size = [], 0
    if cur:
        batches.append(cur)
    log = open(os.path.join(a.work, "files.jsonl"), "a", encoding="utf-8")
    done_path = os.path.join(a.work, "done.txt")
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()
    counts = collections.Counter()
    print(f"{len(rows)} files in {len(batches)} batches", flush=True)
    protected = build_protected([r[0] for r in rows])
    init_worker(a.identities, protected, a.identities_pdf, a.identities_path)

    def run_jobs(jobs):
        """4 worker processes, at most 8 files in flight. A worker death (e.g. out of memory) never hangs the run:
        the files that were in flight are re-run one at a time in their own process; a file that kills its own
        process is then streamed with the low-memory path in this process."""
        from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
        from concurrent.futures.process import BrokenProcessPool

        def lowmem(j, why):
            src, rel, out_root = j
            out_rel = map_path(rel)
            dst = os.path.join(out_root, out_rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            try:
                process_big(src, dst)
                return rel, out_rel, "fallback-lowmem", why
            except Exception as e:
                shutil.copyfile(src, dst)
                return rel, out_rel, "fallback-copy", f"{type(e).__name__}: {str(e)[:120]}"

        def isolated(j):
            ex1 = ProcessPoolExecutor(1, initializer=init_worker, initargs=(a.identities, protected, a.identities_pdf, a.identities_path))
            try:
                return ex1.submit(job, j).result()
            except BrokenProcessPool:
                return lowmem(j, "worker killed (out of memory); processed with low-memory streaming")
            finally:
                ex1.shutdown(wait=True, cancel_futures=True)

        queue = list(jobs)
        suspects = []
        while queue:
            ex = ProcessPoolExecutor(4, initializer=init_worker, initargs=(a.identities, protected, a.identities_pdf, a.identities_path))
            inflight = {}
            broken = False
            while (queue or inflight) and not broken:
                while queue and len(inflight) < 8:
                    j = queue.pop(0)
                    inflight[ex.submit(job, j)] = j
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                for f in done:
                    j = inflight.pop(f)
                    try:
                        yield f.result()
                    except BrokenProcessPool:
                        broken = True
                        suspects.append(j)
                    except Exception as e:
                        yield j[1], map_path(j[1]), "fallback-copy", f"{type(e).__name__}: {str(e)[:120]}"
            if broken:                                # everything still in flight is a suspect too
                suspects.extend(inflight.values())
                print(f"worker died; isolating {len(suspects)} in-flight files", flush=True)
            ex.shutdown(wait=True, cancel_futures=True)
            for j in suspects:
                yield isolated(j)
            suspects = []

    if True:
        only = set()
        for part in filter(None, a.only.split(",")):
            lo, _, hi = part.partition("-")
            only.update(range(int(lo), int(hi or lo) + 1))
        for bi, batch in enumerate(batches):
            if str(bi) in done or (only and bi not in only):
                continue
            t0 = time.time()
            inp = os.path.join(a.work, "in"); out = os.path.join(a.work, "out", "corpus")
            shutil.rmtree(inp, ignore_errors=True); shutil.rmtree(os.path.join(a.work, "out"), ignore_errors=True)
            need = []
            for r in batch:
                cached = os.path.join(a.cache, r[0]) if a.cache else None
                if not (cached and os.path.exists(cached) and os.path.getsize(cached) == int(r[1])):
                    need.append(r)
            if need:
                lst = os.path.join(a.work, "need.tsv")
                open(lst, "w", encoding="utf-8").writelines("\t".join(r) + "\n" for r in need)
                subprocess.run([sys.executable, "-I", os.path.join(HERE, "fetch.py"), lst, inp, "--jobs", "24"], check=False)
            jobs = []
            for r in batch:
                cached = os.path.join(a.cache, r[0]) if a.cache else None
                src = cached if cached and os.path.exists(cached) and os.path.getsize(cached) == int(r[1]) else os.path.join(inp, r[0])
                if os.path.exists(src):
                    jobs.append((src, r[0], out))
                else:
                    counts["missing"] += 1
                    log.write(json.dumps({"path": r[0], "kind": "missing-input"}) + "\n")
            for rel, out_rel, kind, err in run_jobs(jobs):
                counts[kind] += 1
                log.write(json.dumps({"path": rel, "out": out_rel, "kind": kind, "err": err}, ensure_ascii=False) + "\n")
            log.flush()
            t1 = time.time()
            if not a.no_upload:
                while True:   # the token lasts 1 hour: on failure, wait for a fresh one instead of crashing
                    rc = subprocess.run([sys.executable, "-I", os.path.join(HERE, "upload_gcs.py"), os.path.join(a.work, "out"),
                                         a.dest, "--jobs", "32"], env={**os.environ, "MACHINA_UPLOAD_TOKEN": "proxy-injected"}).returncode
                    if rc == 0:
                        break
                    print("UPLOAD FAILED (token expired?) - waiting 60 s for a fresh token", flush=True)
                    open(os.path.join(a.work, "NEED_TOKEN"), "w").write(time.ctime())
                    time.sleep(60)
                if os.path.exists(os.path.join(a.work, "NEED_TOKEN")):
                    os.remove(os.path.join(a.work, "NEED_TOKEN"))
            shutil.rmtree(inp, ignore_errors=True)
            if not a.no_upload:
                shutil.rmtree(os.path.join(a.work, "out"), ignore_errors=True)
            open(done_path, "a").write(f"{bi}\n")
            print(f"batch {bi + 1}/{len(batches)}: process {t1 - t0:.0f}s upload {time.time() - t1:.0f}s {dict(counts)}", flush=True)


if __name__ == "__main__":
    main()
