"""Discover identity candidates from paths, PDFs and OLE files.

    python discover.py manifest.tsv FOCUS_DIR candidates.json

Output: {source: {value: count}} so a human/LLM review can pick identities quickly.
"""
import collections, json, multiprocessing as mp, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,12}")
URLDOM = re.compile(r"(?:https?://|www\.)([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
PATTERNS = {
    "copyright": re.compile(r"(?:©|\(c\)|copyright)\s*(?:\d{4}(?:\s*[-–]\s*\d{4})?)?[,\s]*([A-Z][^\n|]{2,60})", re.I),
    "property_of": re.compile(r"(?:property of|released by|prepared by|prepared for|confidential to|owned by)\s+([A-Z][A-Za-z0-9&.,' -]{1,50})", re.I),
    "title_field": re.compile(r"(?:drawn|checked|approved|designed|eng(?:ineer)?|mfg|qa|author|designer|company|customer|client|dibuj[oó]|revis[oó]|gezeichnet|gepr[uü]ft|name)\s*(?:by)?\s*[:\-]?\s*\n?\s*([A-Z][A-Za-z.]{1,20}(?:[ .][A-Z][A-Za-z.]{1,20}){0,3})", re.I),
}


def path_candidates(manifest):
    c = collections.defaultdict(collections.Counter)
    for line in open(manifest, encoding="utf-8"):
        if line.startswith("#"):
            continue
        p = line.split("\t")[0]
        parts = p.split("/")
        if parts[0] == "archives":
            c["archive_owner"][parts[1].split("__")[0]] += 1
            continue
        kind, proj = parts[1], parts[2]
        if kind == "github":
            c["github_owner"][proj.split("__")[0]] += 1
            c["github_repo"][proj.split("__")[1] if "__" in proj else proj] += 1
        elif kind == "gitlab":
            bits = proj.split("__")
            c["gitlab_owner"][bits[1] if len(bits) > 1 else proj] += 1
        elif kind == "web":
            c["web_domain"][proj] += 1
        else:
            c[kind + "_project"][proj] += 1
    return c


def file_candidates(path):
    out = []
    try:
        with open(path, "rb") as f:
            magic = f.read(8)
        if magic == OLE_MAGIC:
            import olefile
            from oleproc import account_values
            o = olefile.OleFileIO(path)
            try:
                for entry in o.listdir(streams=True, storages=False):
                    if not entry[-1].startswith("\x05"):
                        continue
                    data = o.openstream(entry).read()
                    for pid, (_, _, text, _, _) in account_values(data).items():
                        t = text.strip()
                        if t:
                            out.append((f"ole:{entry[-1][1:]}:{pid}", t))
            finally:
                o.close()
        elif path.lower().endswith(".pdf"):
            import pymupdf
            pymupdf.TOOLS.mupdf_display_errors(False)
            d = pymupdf.open(path)
            try:
                for k in ("author", "title", "subject", "keywords", "creator"):
                    v = (d.metadata or {}).get(k)
                    if v:
                        out.append((f"pdf:{k}", v.strip()))
                text = "\n".join(d[i].get_text() for i in range(min(d.page_count, 4)))
                xmp = d.get_xml_metadata() or ""
            finally:
                d.close()
            for name, rx in PATTERNS.items():
                for m in rx.finditer(text):
                    out.append((f"pdf_text:{name}", m.group(1).strip(" ,.")))
            for m in EMAIL.finditer(text + "\n" + xmp):
                out.append(("email", m.group()))
            for m in URLDOM.finditer(text):
                out.append(("domain", m.group(1).lower()))
    except Exception as e:
        out.append(("defect", type(e).__name__))
    return out


def main():
    manifest, focus, out = sys.argv[1:4]
    cands = path_candidates(manifest)
    files = [os.path.join(d, f) for d, _, fs in os.walk(focus) for f in fs]
    with mp.Pool(4) as pool:
        for res in pool.imap_unordered(file_candidates, files, chunksize=16):
            for src, val in res:
                cands[src][val] += 1
    json.dump({k: dict(v.most_common()) for k, v in cands.items()}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=0)
    for k, v in sorted(cands.items()):
        print(f"{k:40s} {len(v):6d} distinct  e.g. {list(dict(v.most_common(4)))}")


if __name__ == "__main__":
    main()
