"""Inventory pass: pull candidate identifiers out of every file, by format.

    python inventory.py ROOT OUT.jsonl

Writes one JSON line per (file, source, value). Read-only on ROOT. Never raises on a bad file.
"""
import io, json, os, re, sys, zipfile

EMAIL = re.compile(rb"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63})*\.[A-Za-z]{2,12}")
URL = re.compile(rb"(?:https?|ftp)://[A-Za-z0-9.-]+(?:/[^\s\"'<>)\]]*)?")
EMAIL16 = re.compile(rb"(?:[A-Za-z0-9._%+-]\x00){1,64}@\x00(?:[A-Za-z0-9.-]\x00){3,80}")
STEP_HDR = re.compile(rb"FILE_NAME\s*\((.*?)\)\s*;", re.S)
STEP_STR = re.compile(rb"'((?:[^']|'')*)'")
STEP_PRODUCT = re.compile(rb"PRODUCT\s*\(\s*'((?:[^']|'')*)'\s*,\s*'((?:[^']|'')*)'", re.S)
KV = re.compile(rb"(?i)(author|company|organi[sz]ation|owner|drawn\s*by|checked\s*by|approved\s*by|designer|engineer|creator|copyright|customer|project|part\s*(?:no|number)|dwg\s*no)\s*[:=]\s*([^\r\n;<]{2,80})")

TEXT_EXT = {".step", ".stp", ".iges", ".igs", ".dxf", ".sat", ".obj", ".svg", ".wrl", ".txt", ".md", ".xml",
            ".json", ".csv", ".html", ".htm", ".ini", ".cfg", ".yaml", ".yml", ".scad", ".kicad_pcb", ".kicad_sch",
            ".sch", ".brd", ".gcode", ".mtl", ".ply", ".x_t", ".urdf", ".sdf", ".dae", ".asc"}
ZIP_EXT = {".zip", ".3mf", ".fcstd", ".f3d", ".docx", ".xlsx", ".pptx", ".odt"}
OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
HEAD = 4 << 20   # bytes scanned at the start of big files
TAIL = 1 << 20   # and at the end


def dec(b):
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("latin-1", "replace")


def sample(path, size):
    with open(path, "rb") as f:
        if size <= HEAD + TAIL:
            return f.read()
        a = f.read(HEAD)
        f.seek(size - TAIL)
        return a + b"\n" + f.read()


def regex_hits(buf, emit, where):
    for m in EMAIL.finditer(buf):
        emit(where + ":email", m.group())
    for m in URL.finditer(buf):
        emit(where + ":url", m.group())
    for m in EMAIL16.finditer(buf):
        emit(where + ":email16", m.group().replace(b"\x00", b""))
    for m in KV.finditer(buf):
        emit(where + ":kv:" + m.group(1).decode("latin-1").lower(), m.group(2).strip())


def step(buf, emit):
    m = STEP_HDR.search(buf[:200000])
    if m:
        for i, s in enumerate(STEP_STR.findall(m.group(1))):
            if s.strip():
                emit(f"step:file_name[{i}]", s)
    for m in STEP_PRODUCT.finditer(buf):
        emit("step:product_id", m.group(1)); emit("step:product_name", m.group(2))


def ole(path, emit):
    import olefile
    o = olefile.OleFileIO(path)
    try:
        for entry in o.listdir(streams=True, storages=False):
            name = "/".join(entry)
            emit("ole:stream", name.encode("utf-8", "replace"))
            if entry[-1].startswith("\x05"):
                try:
                    props = o.getproperties(entry, convert_time=True)
                except Exception:
                    continue
                for k, v in props.items():
                    if isinstance(v, bytes) and v.strip(b"\x00 "):
                        emit(f"ole:prop:{name}:{k}", v.strip(b"\x00"))
                    elif isinstance(v, str) and v.strip():
                        emit(f"ole:prop:{name}:{k}", v.strip().encode("utf-8"))
    finally:
        o.close()


def pdf(path, emit):
    import fitz
    doc = fitz.open(path)
    try:
        for k, v in (doc.metadata or {}).items():
            if v:
                emit("pdf:meta:" + k, v.encode("utf-8"))
        xmp = doc.get_xml_metadata()
        if xmp:
            regex_hits(xmp.encode("utf-8"), emit, "pdf:xmp")
            for m in re.finditer(r"<(dc:creator|dc:rights|xmp:CreatorTool|pdf:Producer|photoshop:AuthorsPosition)[^>]*>(.*?)</\1>", xmp, re.S):
                emit("pdf:xmp:" + m.group(1), re.sub(r"<[^>]+>", " ", m.group(2)).strip().encode("utf-8"))
        for i in range(doc.embfile_count()):
            emit("pdf:embedded", doc.embfile_info(i).get("filename", "").encode("utf-8"))
        text = "".join(doc[i].get_text() for i in range(min(3, doc.page_count)))
        regex_hits(text.encode("utf-8"), emit, "pdf:text")
        emit("pdf:text_sample", text[:600].encode("utf-8"))
    finally:
        doc.close()


def zipped(path, emit):
    with zipfile.ZipFile(path) as z:
        for info in z.infolist()[:5000]:
            emit("zip:member", info.filename.encode("utf-8", "replace"))
            n = info.filename.lower()
            if n.endswith((".xml", ".rels", ".model", ".json", ".txt")) and info.file_size < 20 << 20:
                data = z.read(info)
                regex_hits(data[:HEAD], emit, "zip:" + os.path.splitext(n)[1])
                for m in re.finditer(rb'(?i)(?:name|value|label|Author|Company|Designer|Title|Copyright)="([^"]{2,120})"', data[:HEAD]):
                    emit("zip:attr", m.group(1))


def scan(root, out):
    with open(out, "w", encoding="utf-8") as fo:
        for dirpath, _, files in os.walk(root):
            for fn in files:
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, root)
                ext = os.path.splitext(fn)[1].lower()
                seen = set()

                def emit(src, val, rel=rel, ext=ext):
                    v = dec(val) if isinstance(val, bytes) else val
                    v = v.strip()
                    if v and (src, v) not in seen:
                        seen.add((src, v))
                        fo.write(json.dumps({"path": rel, "ext": ext, "src": src, "value": v[:300]}, ensure_ascii=False) + "\n")

                try:
                    size = os.path.getsize(path)
                    emit("path:dir", os.path.dirname(rel)); emit("path:file", fn)
                    if size == 0:
                        emit("defect", "empty"); continue
                    with open(path, "rb") as f:
                        magic = f.read(8)
                    buf = sample(path, size)
                    if ext in (".step", ".stp", ".p21"):
                        step(buf, emit)
                    if magic == OLE_MAGIC:
                        ole(path, emit)
                    elif ext == ".pdf":
                        pdf(path, emit)
                    elif magic[:2] == b"PK":
                        zipped(path, emit)
                    elif ext == ".stl" and not buf[:5].lower() == b"solid":
                        emit("stl:header", buf[:80].rstrip(b"\x00 "))
                    regex_hits(buf, emit, "bytes")
                except Exception as e:
                    emit("defect", f"{type(e).__name__}: {e}"[:200])


if __name__ == "__main__":
    scan(sys.argv[1], sys.argv[2])
