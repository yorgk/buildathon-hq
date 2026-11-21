"""In-place PDF text replacement at the content-stream level.

For every page and every Form XObject, each text-showing operator (Tj, TJ, ', ") is decoded with its font's
ToUnicode map (or a single-byte encoding). Identity matches inside one string or one TJ array are cut out and
replaced, at the same spot in the stream, by the pseudonym drawn in Helvetica with horizontal scaling chosen
so it occupies exactly the original width. Text order and positions are therefore preserved for both
stream-order readers (pypdf, PyMuPDF) and layout readers (pdfplumber/pdfminer).

Anything this pass cannot do (text split across operators, Type3 fonts, no decoder) is left for the
redaction pass in pdfproc.py.
"""
import re

import pikepdf
import pymupdf

PS_FONT = pikepdf.Name("/PsHelv")


def _helv(pdf):
    return pdf.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.Font, Subtype=pikepdf.Name.Type1,
                                                BaseFont=pikepdf.Name.Helvetica,
                                                Encoding=pikepdf.Name.WinAnsiEncoding))


# ---------------------------------------------------------------- font decoding
def _parse_cmap(data):
    """ToUnicode CMap -> ({code_bytes: str}, code_lengths)."""
    m = {}
    lens = set()
    txt = data.decode("latin-1", "replace")
    for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*begincodespacerange|<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", ""):
        pass
    for block in re.findall(r"begincodespacerange(.*?)endcodespacerange", txt, re.S):
        for lo, hi in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
            lens.add(len(lo) // 2)

    def u(h):
        try:
            return bytes.fromhex(h).decode("utf-16-be", "replace")
        except Exception:
            return ""
    for block in re.findall(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block):
            m[bytes.fromhex(src)] = u(dst)
            lens.add(len(src) // 2)
    for block in re.findall(r"beginbfrange(.*?)endbfrange", txt, re.S):
        for lo, hi, rest in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", block):
            n = len(lo) // 2
            lens.add(n)
            a, b = int(lo, 16), int(hi, 16)
            if b - a > 5000:
                continue
            if rest.startswith("["):
                dsts = re.findall(r"<([0-9A-Fa-f]*)>", rest)
                for k, d in enumerate(dsts):
                    if a + k <= b:
                        m[(a + k).to_bytes(n, "big")] = u(d)
            else:
                base = int(rest[1:-1] or "0", 16)
                blen = max(len(rest[1:-1]) // 2, 2)
                for k in range(b - a + 1):
                    try:
                        m[(a + k).to_bytes(n, "big")] = (base + k).to_bytes(blen, "big").decode("utf-16-be", "replace")
                    except Exception:
                        pass
    return m, sorted(lens) or [1]


class Font:
    def __init__(self, fdict):
        self.ok = True
        self.map, self.lens = {}, [1]
        st = fdict.get("/Subtype")
        self.type0 = st == "/Type0"
        if st == "/Type3":
            self.ok = False
        tu = fdict.get("/ToUnicode")
        if tu is not None:
            try:
                self.map, self.lens = _parse_cmap(tu.read_bytes())
            except Exception:
                self.map = {}
        if not self.map:
            if self.type0:
                self.ok = False
            else:
                self.lens = [1]
        # widths
        self.dw, self.w = 1000.0, {}
        try:
            if self.type0:
                d = fdict["/DescendantFonts"][0]
                self.dw = float(d.get("/DW", 1000))
                W = d.get("/W")
                if W is not None:
                    W = list(W); i = 0
                    while i < len(W):
                        c = int(W[i])
                        if isinstance(W[i + 1], pikepdf.Array):
                            for k, wv in enumerate(W[i + 1]):
                                self.w[c + k] = float(wv)
                            i += 2
                        else:
                            for c2 in range(c, int(W[i + 1]) + 1):
                                self.w[c2] = float(W[i + 2])
                            i += 3
            else:
                fc = int(fdict.get("/FirstChar", 0))
                for k, wv in enumerate(fdict.get("/Widths", [])):
                    self.w[fc + k] = float(wv)
                self.dw = 500.0
        except Exception:
            pass

    def decode(self, raw):
        """bytes -> [(char_text, code_int, nbytes)]"""
        out, i = [], 0
        lens = sorted(self.lens, reverse=True)
        while i < len(raw):
            for n in lens:
                b = raw[i:i + n]
                if len(b) == n and (b in self.map or n == min(lens)):
                    t = self.map.get(b)
                    if t is None:
                        t = b.decode("cp1252", "replace") if n == 1 else "�"
                    out.append((t, int.from_bytes(b, "big"), n))
                    i += n
                    break
            else:
                i += 1
        return out

    def width(self, code):
        return self.w.get(code, self.dw)


# ---------------------------------------------------------------- stream rewrite
def _rewrite_stream(pdf, owner, reg, fonts_cache, stats):
    """owner: page or Form XObject (has /Resources and a content stream)."""
    is_page = isinstance(owner, pikepdf.Page)
    res = owner.resources if is_page else owner.get("/Resources")
    if res is None:
        return
    fontres = res.get("/Font") or {}
    try:
        ops = pikepdf.parse_content_stream(owner)
    except Exception:
        return
    cur_font, cur_name, fs, tz, tc = None, None, 10.0, 100.0, 0.0
    out = []
    changed = False
    for operands, op in ops:
        opn = str(op)
        if opn == "Tf" and len(operands) == 2:
            cur_name = operands[0]
            try:
                fs = float(operands[1])
            except Exception:
                fs = 10.0
            fobj = fontres.get(cur_name) if fontres else None
            if fobj is not None:
                key = fobj.objgen if fobj.is_indirect else id(fobj)
                if key not in fonts_cache:
                    try:
                        fonts_cache[key] = Font(fobj)
                    except Exception:
                        fonts_cache[key] = None
                cur_font = fonts_cache[key]
            else:
                cur_font = None
        elif opn == "Tz" and operands:
            try:
                tz = float(operands[0])
            except Exception:
                pass
        elif opn == "Tc" and operands:
            try:
                tc = float(operands[0])
            except Exception:
                pass
        if opn in ("Tj", "TJ", "'", '"') and cur_font is not None and cur_font.ok:
            if opn == "TJ":
                elems = list(operands[0])
            else:
                elems = [operands[-1]]
            new_ops = _replace_in_show(elems, opn, operands, cur_font, cur_name, fs, tz, tc, reg, stats)
            if new_ops is not None:
                out.extend(new_ops)
                changed = True
                continue
        out.append((operands, op))
    if changed:
        if PS_FONT not in fontres:
            if "/Font" not in res:
                res["/Font"] = pikepdf.Dictionary()
                fontres = res["/Font"]
            fontres[PS_FONT] = _helv(pdf)
        data = pikepdf.unparse_content_stream(out)
        if is_page:
            owner.obj["/Contents"] = pdf.make_stream(data)
        else:
            owner.write(data)


def _replace_in_show(elems, opn, operands, font, fname, fs, tz, tc, reg, stats):
    """Return replacement op list for a text-showing op, or None if nothing to replace."""
    chars = []                         # (text, elem_index, byte_start, byte_end, code)
    for ei, e in enumerate(elems):
        if isinstance(e, pikepdf.String):
            raw = bytes(e)
            pos = 0
            for t, code, n in font.decode(raw):
                chars.append((t, ei, pos, pos + n, code))
                pos += n
    if not chars:
        return None
    text = "".join(c[0] for c in chars)
    # char index -> position in text (chars may decode to multi-char strings)
    starts, acc = [], 0
    for c in chars:
        starts.append(acc); acc += len(c[0])
    matches = reg._matches(text)
    if not matches:
        return None
    # map text spans to char-index spans
    spans = []
    for st, en, ident in matches:
        ci = [k for k, s0 in enumerate(starts) if s0 >= st and s0 < en]
        if ci:
            spans.append((ci[0], ci[-1] + 1, ident["pseudonym"]))
    if not spans:
        return None
    # build a flat sequence of items: ('g', char_index) for glyphs and ('k', number) for kerning, in order
    seq = []
    ch_by_elem = {}
    for k, c in enumerate(chars):
        ch_by_elem.setdefault(c[1], []).append(k)
    for ei, e in enumerate(elems):
        if isinstance(e, pikepdf.String):
            seq += [("g", k) for k in ch_by_elem.get(ei, [])]
        else:
            try:
                seq.append(("k", float(e)))
            except Exception:
                pass
    span_at = {s[0]: s for s in spans}
    inside = set()
    for a, b, _ in spans:
        inside.update(range(a, b))
    out, run = [], []                  # run: current TJ array being built (pikepdf objects)
    cur_bytes, cur_bytes_elem = b"", None

    def flush_bytes():
        nonlocal cur_bytes
        if cur_bytes:
            run.append(pikepdf.String(cur_bytes)); cur_bytes = b""

    def flush_run():
        flush_bytes()
        if run:
            out.append(([pikepdf.Array(list(run))], pikepdf.Operator("TJ")))
            run.clear()

    raw_by_elem = {ei: bytes(e) for ei, e in enumerate(elems) if isinstance(e, pikepdf.String)}
    i = 0
    if opn in ("'", '"'):              # move to next line first, then show via TJ
        out.append(([], pikepdf.Operator("T*")))
        if opn == '"':
            out.append(([operands[0]], pikepdf.Operator("Tw")))
            out.append(([operands[1]], pikepdf.Operator("Tc")))
    while i < len(seq):
        kind, v = seq[i]
        if kind == "g" and v in span_at:
            a, b, pseudo = span_at[v]
            # original advance of the replaced glyphs (+ kerning inside the span), in text-space units
            adv = 0.0
            j = i
            while j < len(seq) and (seq[j][0] == "k" or seq[j][1] < b):
                kk, vv = seq[j]
                if kk == "g":
                    adv += (font.width(chars[vv][4]) / 1000.0 * fs + tc) * tz / 100.0
                else:
                    adv += -vv / 1000.0 * fs * tz / 100.0
                j += 1
                if kk == "g" and vv == b - 1:
                    break
            flush_run()
            neww = pymupdf.get_text_length(pseudo, fontname="helv", fontsize=fs) * tz / 100.0
            scale = max(10.0, min(400.0, tz * adv / neww)) if neww > 0 and adv > 0 else tz
            # keep char spacing out of the pseudonym's advance: set Tc 0 inside, restore after
            out.append(([PS_FONT, fs], pikepdf.Operator("Tf")))
            out.append(([scale], pikepdf.Operator("Tz")))
            out.append(([0], pikepdf.Operator("Tc")))
            out.append(([pikepdf.String(pseudo.encode("cp1252", "replace"))], pikepdf.Operator("Tj")))
            out.append(([tc], pikepdf.Operator("Tc")))
            out.append(([tz], pikepdf.Operator("Tz")))
            out.append(([fname, fs], pikepdf.Operator("Tf")))
            stats["inplace"] = stats.get("inplace", 0) + 1
            i = j
            continue
        if kind == "g":
            c = chars[v]
            cur_bytes += raw_by_elem[c[1]][c[2]:c[3]]
        else:
            flush_bytes()
            run.append(v)
        i += 1
    flush_run()
    return out


def rewrite_pdf_inplace(src, dst, reg):
    stats = {"inplace": 0}
    with pikepdf.open(src) as pdf:
        fonts_cache = {}
        done_x = set()

        def walk_xobjects(res):
            xo = res.get("/XObject") if res is not None else None
            if not xo:
                return
            for name, x in xo.items():
                try:
                    if x.get("/Subtype") == "/Form" and x.objgen not in done_x:
                        done_x.add(x.objgen)
                        _rewrite_stream(pdf, x, reg, fonts_cache, stats)
                        walk_xobjects(x.get("/Resources"))
                except Exception:
                    continue

        for page in pdf.pages:
            try:
                page.contents_coalesce()
                _rewrite_stream(pdf, page, reg, fonts_cache, stats)
                walk_xobjects(page.resources)
            except Exception:
                continue
        pdf.save(dst)
    return stats
