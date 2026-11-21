"""De-identify an OLE compound file (Inventor, Solid Edge, old SolidWorks, Office) in place.

Every stream is scanned for identity variants in single-byte (latin-1/UTF-8) and UTF-16LE form and each
hit is overwritten with the identity's pseudonym padded to the same byte length. Stream sizes never
change, so the container (FAT, directory, property-set offsets) stays valid.
"""
import shutil
import olefile


def _variants(reg):
    """[(bytes pattern, identity)] in both encodings, longest first."""
    out = []
    for ident in reg.items:
        if ident.get("scope", "global") != "global":
            continue
        for v in ident["variants"]:
            if len(v) < 3:
                continue
            for enc in ("latin-1", "utf-16-le"):
                try:
                    out.append((v.encode(enc), v, enc, ident))
                except UnicodeEncodeError:
                    pass
            try:
                b = v.encode("utf-8")
                if b != v.encode("latin-1", "ignore"):
                    out.append((b, v, "utf-8", ident))
            except UnicodeEncodeError:
                pass
    out.sort(key=lambda t: -len(t[0]))
    return out


def _boundary_ok(data, i, j, step):
    def alnum(b):
        return (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122)
    before = data[i - step] if i - step >= 0 else 0
    after = data[j] if j < len(data) else 0
    return not alnum(before) and not alnum(after)


def _automaton(pats):
    import ahocorasick
    A = ahocorasick.Automaton()
    for pat, v, enc, ident in pats:
        k = pat.lower().decode("latin-1")          # bytes viewed 1:1 as latin-1 text
        if k not in A:
            A.add_word(k, (len(k), enc, ident))
    if len(A):
        A.make_automaton()
    return A


_AC = {}


def rewrite_bytes(data, pats, reg, cache=True, loose=False):
    """Case-insensitive same-length replacement in one pass. Returns (new bytes, hits)."""
    if cache:
        key = id(pats)
        if key not in _AC:
            _AC[key] = (_automaton(pats), pats)     # keep pats alive so its id cannot be reused
        A = _AC[key][0]
    else:
        A = _automaton(pats)
    if not len(A) or not data:
        return data, 0
    low = data.lower()
    found = []
    for end, (n, enc, ident) in A.iter(low.decode("latin-1")):
        i, j = end - n + 1, end + 1
        step = 2 if enc == "utf-16-le" else 1
        aligned = enc != "utf-16-le" or i % 2 == 0 or (i >= 1 and low[i - 1] == 0)   # odd offset: char-aligned if prev high byte is 0
        if loose or (aligned and _boundary_ok(low, i, j, step)):
            found.append((i, j, enc, ident))
    if not found:
        return data, 0
    found.sort(key=lambda t: (t[0], -(t[1] - t[0])))
    buf = bytearray(data)
    last = -1
    hits = 0
    for i, j, enc, ident in found:
        if i < last:
            continue
        n = j - i
        chars = n // 2 if enc == "utf-16-le" else n
        rep = reg.fixed(ident, chars)
        rb = rep.encode("utf-16-le" if enc == "utf-16-le" else "latin-1", "replace")
        rb = rb[:n].ljust(n, b"\x00" if enc == "utf-16-le" else b" ")
        buf[i:j] = rb
        last = j
        hits += 1
    return bytes(buf), hits


def _rw_all(b, pats, reg, local_pats):
    new, hits = rewrite_bytes(b, pats, reg)
    if local_pats:
        strong = [p for p in local_pats if len(p[1]) >= 5]
        weak = [p for p in local_pats if len(p[1]) < 5]
        if strong:
            new, h2 = rewrite_bytes(new, strong, reg, cache=False, loose=True); hits += h2
        if weak:
            new, h2 = rewrite_bytes(new, weak, reg, cache=False); hits += h2
    return new, hits


def _recompress(raw, target):
    """Compress raw to exactly target bytes if possible, else the smallest result <= target (caller pads)."""
    import zlib
    best = None
    for level in (6, 9, 5, 7, 8, 4, 3, 2, 1):
        for mem in (8, 9):
            for strat in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED):
                c = zlib.compressobj(level, zlib.DEFLATED, 15, mem, strat)
                out = c.compress(raw) + c.flush()
                if len(out) == target:
                    return out
                if len(out) < target and (best is None or len(out) > len(best)):
                    best = out
    return best


def rewrite_zlib(data, rewrite, max_tries=400):
    """Identity replacement inside zlib-compressed regions of a stream, keeping the stream size unchanged:
    decompress -> same-length rewrite -> recompress to the same (or smaller, zero-padded) size."""
    import zlib
    if len(data) < 8 or len(data) > (64 << 20):
        return data, 0
    buf = bytearray(data)
    hits_total, tries, k = 0, 0, 0
    while tries < max_tries:
        k = buf.find(b"\x78", k)
        if k < 0 or k + 2 > len(buf):
            break
        if (buf[k] * 256 + buf[k + 1]) % 31 != 0 or buf[k + 1] not in (0x01, 0x5E, 0x9C, 0xDA):
            k += 1; continue
        tries += 1
        d = zlib.decompressobj()
        try:
            raw = d.decompress(bytes(buf[k:]))
        except Exception:
            k += 1; continue
        if not d.eof or not raw:
            k += 1; continue
        used = len(buf) - k - len(d.unused_data)
        new_raw, hits = rewrite(raw)
        if hits and len(new_raw) == len(raw):
            comp = _recompress(new_raw, used)
            if comp is not None:
                block = comp + b"\x00" * (used - len(comp))
                try:
                    ok = zlib.decompressobj().decompress(block) == new_raw
                except Exception:
                    ok = False
                if ok:
                    buf[k:k + used] = block
                    hits_total += hits
        k += max(used, 1)
    return bytes(buf), hits_total


def process_ole(src, dst, reg, pats=None):
    pats = pats if pats is not None else _variants(reg)
    shutil.copyfile(src, dst)
    stats = {"streams": 0, "hits": 0}
    ole = olefile.OleFileIO(dst, write_mode=True)
    try:
        # accounts saved in THIS file: replace them in every stream of the file, even short/common names
        local = {}
        for entry in ole.listdir(streams=True, storages=False):
            name = entry[-1]
            if name in ACCOUNT_PIDS:
                try:
                    vals = account_values(ole.openstream(entry).read())
                except Exception:
                    continue
                for pid, (_, _, text, _, _) in vals.items():
                    t = text.strip()
                    if pid in ACCOUNT_PIDS[name] and len(t) >= 4 and (not t.isdigit() or len(t) >= 7):
                        local[t] = reg.lookup(t) or reg.add(ACCOUNT_PIDS[name][pid], t)
        local_pats = []
        for t, ident in local.items():
            for enc in ("latin-1", "utf-16-le"):
                try:
                    local_pats.append((t.encode(enc), t, enc, ident))
                except UnicodeEncodeError:
                    pass
        local_pats.sort(key=lambda x: -len(x[0]))
        for entry in ole.listdir(streams=True, storages=False):
            size = ole.get_size(entry)
            if size == 0 or size > 64 << 20:
                continue
            data = ole.openstream(entry).read()
            new, changed = rewrite_accounts(data, entry[-1], reg)
            new, zh = rewrite_zlib(new, lambda b: _rw_all(b, pats, reg, local_pats))
            stats["zlib_hits"] = stats.get("zlib_hits", 0) + zh
            new, hits = rewrite_bytes(new, pats, reg)
            if local_pats:
                strong = [p for p in local_pats if len(p[1]) >= 5]       # this file's own accounts: anywhere
                weak = [p for p in local_pats if len(p[1]) < 5]
                if strong:
                    new, h2 = rewrite_bytes(new, strong, reg, cache=False, loose=True); hits += h2
                if weak:
                    new, h2 = rewrite_bytes(new, weak, reg, cache=False); hits += h2
            hits += len(changed) + zh
            stats["streams"] += 1
            if hits:
                ole.write_stream(entry, new)
                stats["hits"] += hits
    finally:
        ole.close()
    return stats


# ---- targeted property-set rewrite (works for any length, e.g. 2-letter account names) ----
import struct

ACCOUNT_PIDS = {
    "\x05SummaryInformation": {4: "user", 8: "user"},                 # Author, LastAuthor
    "\x05DocumentSummaryInformation": {14: "person", 15: "org"},      # Manager, Company
    "\x05Zrxrt4arFafyu34gYa3l3ohgHg": {4: "user", 8: "user"},        # Inventor Summary: Author, LastAuthor
    "\x05Qz4dgm1gRjudbpksAayal4qdGf": {16: "user"},                  # Inventor Design Tracking Control: account
    "\x05PypkizqiUjudbposAayal4qdGf": {41: "user", 10: "person", 42: "person", 43: "person",
                                         13: "person", 14: "person", 44: "person"},  # Inventor Design Tracking:
                                                                                  # Designer, Checked By, Engineer...
}
CODEPAGES = {936: "gbk", 950: "big5", 932: "cp932", 949: "cp949", 1252: "cp1252", 65001: "utf-8", 1200: "utf-16-le"}


def _props(data, section=0):
    """Yield (pid, value_offset, vt) for one section of a property-set stream."""
    if len(data) < 48:
        return
    nsec = struct.unpack_from("<I", data, 24)[0]
    if section >= min(nsec, 4):
        return
    sec_off = struct.unpack_from("<I", data, 28 + 20 * section + 16)[0]
    if sec_off + 8 > len(data):
        return
    n = struct.unpack_from("<I", data, sec_off + 4)[0]
    for k in range(min(n, 1024)):
        if sec_off + 16 + 8 * k > len(data):
            break
        pid, off = struct.unpack_from("<II", data, sec_off + 8 + 8 * k)
        vo = sec_off + off
        if vo + 4 <= len(data):
            yield pid, vo, struct.unpack_from("<I", data, vo)[0] & 0xFFFF


def account_values(data, section=0):
    """{pid: (start, length_bytes, text, kind)} for string properties, decoded with the stream's codepage."""
    props = list(_props(data, section))
    cp = 1252
    for pid, vo, vt in props:
        if pid == 1 and vt == 2:
            cp = struct.unpack_from("<h", data, vo + 4)[0] & 0xFFFF
    out = {}
    for pid, vo, vt in props:
        if vt == 0x1E and vo + 8 <= len(data):          # VT_LPSTR
            n = struct.unpack_from("<I", data, vo + 4)[0]
            raw = data[vo + 8: vo + 8 + n]
            text = raw.split(b"\x00")[0].decode(CODEPAGES.get(cp, "cp1252"), "replace")
            out[pid] = (vo + 8, n, text, "a", CODEPAGES.get(cp, "cp1252"))
        elif vt == 0x1F and vo + 8 <= len(data):        # VT_LPWSTR
            n = struct.unpack_from("<I", data, vo + 4)[0] * 2
            raw = data[vo + 8: vo + 8 + n]
            out[pid] = (vo + 8, n, raw.decode("utf-16-le", "replace").split("\x00")[0], "w", "utf-16-le")
    return out


def rewrite_accounts(data, stream_name, reg):
    """Saved-account fields -> pseudonym; every other string property (any section) -> identity mapping.

    Values are rewritten in place, NUL-padded to the same byte size, so offsets never move.
    """
    if not stream_name.startswith("\x05"):
        return data, []
    pids = ACCOUNT_PIDS.get(stream_name, {})
    buf = bytearray(data)
    changed = []
    for section in range(4):
        vals = account_values(bytes(buf), section)
        if not vals:
            if section > 0:
                break
            continue
        for pid, (start, n, text, kind, enc) in vals.items():
            t = text.strip()
            if not t or pid in (0, 1):
                continue
            if section == 0 and pid in pids:
                ident = reg.lookup(t) or reg.add(pids[pid], t)
                new = ident["pseudonym"]
            else:
                new = reg.replace_field(t)
                if new == t:
                    continue
            rep = new.encode(enc, "replace")
            room = n - (2 if kind == "w" else 1)
            rep = rep[: max(room, 0)]
            buf[start:start + n] = rep + b"\x00" * (n - len(rep))
            changed.append((t, new))
    return bytes(buf), changed

