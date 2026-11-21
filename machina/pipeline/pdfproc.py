"""De-identify one PDF: visible text, metadata, XMP, annotations, outline, embedded file names.

Visible text: each identity occurrence is redacted (text only; drawings and images untouched) and the
pseudonym is written back at the same spot, so a title block still reads as a title block.
"""
import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)


def _fit(rect, text, horizontal):
    length = rect.width if horizontal else rect.height
    height = rect.height if horizontal else rect.width
    return max(3.0, min(height * 0.85, length / (0.52 * max(len(text), 1))))


def _key(rect):
    return tuple(round(float(x), 1) for x in rect)


def _relink(page, links):
    """Make every link target on the page the rewritten one: update in place, re-insert ones redaction removed."""
    want = {_key(l["from"]): l for l in links if l.get("from") is not None}
    try:
        existing = page.get_links()
    except Exception:
        existing = []
    seen = set()
    for l in existing:
        k = _key(l["from"])
        seen.add(k)
        w = want.get(k)
        if w and w.get("uri") and l.get("uri") != w["uri"]:
            try:
                l["uri"] = w["uri"]
                page.update_link(l)
            except Exception:
                try:
                    page.delete_link(l)
                    page.insert_link({kk: vv for kk, vv in w.items() if kk not in ("xref", "id")})
                except Exception:
                    pass
    for k, w in want.items():
        if k not in seen:
            try:
                page.insert_link({kk: vv for kk, vv in w.items() if kk not in ("xref", "id")})
            except Exception:
                pass


import re as _re

_URI_RX = _re.compile(r"/URI\s*\(((?:\\.|[^\\)])*)\)|/URI\s*<([0-9A-Fa-f\s]*)>")


def _rewrite_uris(doc, reg):
    """Low-level: rewrite every /URI string in every non-stream object (covers inline link annotations)."""
    hits = 0
    for xref in range(1, doc.xref_length()):
        try:
            if doc.xref_is_stream(xref):
                continue
            src = doc.xref_object(xref, compressed=True)
        except Exception:
            continue
        if "/URI" not in src:
            continue

        def sub(m):
            nonlocal hits
            if m.group(1) is not None:
                raw = m.group(1)
                txt = _re.sub(r"\\(.)", r"\1", raw)
                new = reg.replace_text(txt)
                if new == txt:
                    return m.group(0)
                hits += 1
                esc = new.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                return "/URI (" + esc + ")"
            try:
                txt = bytes.fromhex(_re.sub(r"\s", "", m.group(2))).decode("latin-1")
            except Exception:
                return m.group(0)
            new = reg.replace_text(txt)
            if new == txt:
                return m.group(0)
            hits += 1
            return "/URI <" + new.encode("latin-1", "replace").hex() + ">"

        new_src = _URI_RX.sub(sub, src)
        if new_src != src:
            try:
                doc.update_object(xref, new_src)
            except Exception:
                pass
    return hits


def _process_page(page, reg, stats):
    # link targets (URLs, mailto) and form-field values are hidden surfaces the text layer does not show
    links = []
    try:
        for link in page.get_links():
            uri = link.get("uri")
            if uri:
                nu = reg.replace_text(uri)
                if nu != uri:
                    stats["meta_hits"] += 1
                link["uri"] = nu
            links.append(link)
        for w in page.widgets() or []:
            v = w.field_value
            if isinstance(v, str) and v:
                nv = reg.replace_text(v)
                if nv != v:
                    w.field_value = nv; w.update(); stats["meta_hits"] += 1
    except Exception:
        pass
    text = page.get_text()
    hits = reg.find(text.replace("\n", " "))          # names broken across lines still match
    if not hits:
        if any(l.get("uri") for l in links):
            _relink(page, links)
        return
    todo = []
    for found, ident in {(f, id(i)): (f, i) for f, i in hits}.values():
        quads = page.search_for(found, quads=True)
        if quads:
            todo += [(q, ident["pseudonym"]) for q in quads]
            continue
        parts = [x for x in found.split(" ") if x]
        if len(parts) > 1:                             # split over lines: redact each part, write once
            first = True
            for part in parts:
                for q in page.search_for(part, quads=True):
                    todo.append((q, ident["pseudonym"] if first else ""))
                    first = False
    if not todo:
        return
    for quad, _ in todo:
        page.add_redact_annot(quad.rect, fill=None, cross_out=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                          graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    for grow in (1.0, 2.5):                        # verify: glyphs whose boxes poke out survive -> widen and redo
        left = reg.find(page.get_text().replace("\n", " "))
        if not left:
            break
        extra = []
        for found, ident in left:
            for q in page.search_for(found, quads=True):
                extra.append(q)
                if not any(abs(q.rect.x0 - t.rect.x0) < 2 and abs(q.rect.y0 - t.rect.y0) < 2 for t, _ in todo):
                    todo.append((q, ident["pseudonym"]))
        if not extra:
            break
        for q in extra:
            r = q.rect
            page.add_redact_annot(pymupdf.Rect(r.x0 - grow, r.y0 - grow, r.x1 + grow, r.y1 + grow), fill=None, cross_out=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    _relink(page, links)
    for quad, pseudo in todo:
        if not pseudo:
            continue
        horizontal = abs(quad.ul.y - quad.ur.y) < abs(quad.ul.x - quad.ur.x)
        r = quad.rect
        fs = _fit(r, pseudo, horizontal)
        if horizontal:
            page.insert_text((r.x0, r.y1 - r.height * 0.2), pseudo, fontsize=fs, fontname="helv")
        else:
            up = quad.ul.y > quad.ur.y      # text running bottom-to-top
            pt = (r.x1 - r.width * 0.2, r.y1) if up else (r.x0 + r.width * 0.2, r.y0)
            page.insert_text(pt, pseudo, fontsize=fs, fontname="helv", rotate=90 if up else 270)
        stats["text_hits"] += 1
    # annotations (comments, stamps) carry free text too
    for annot in page.annots() or []:
        info = annot.info
        new = {k: reg.replace_text(v) for k, v in info.items() if isinstance(v, str)}
        if any(new[k] != info.get(k) for k in new):
            annot.set_info(new); annot.update()


def _ocr(dst, reg, st):
    """Text-less pages (scans, vector lettering): OCR -> cover identity hits -> write pseudonym; never fatal."""
    import os, shutil
    if os.environ.get("MACHINA_NO_OCR"):
        return
    bak = dst + ".bak2"
    try:
        shutil.copyfile(dst, bak)
        from pdfocr import ocr_redact
        st["ocr_hits"] = ocr_redact(dst, reg)
        pymupdf.open(dst).close()
    except Exception:
        if os.path.exists(bak):
            shutil.copyfile(bak, dst)
    finally:
        if os.path.exists(bak):
            os.remove(bak)


def _deep(dst, reg, st):
    """Hidden surfaces (annotations, structure tree, XMP everywhere, OCG names, custom Info keys); never fatal."""
    import os, shutil
    bak = dst + ".bak"
    try:
        shutil.copyfile(dst, bak)
        from pdfdeep import deep_rewrite
        st.update({"deep_" + k: v for k, v in deep_rewrite(dst, reg).items()})
        pymupdf.open(dst).close()                      # still opens -> keep
    except Exception:
        if os.path.exists(bak):
            shutil.copyfile(bak, dst)
    finally:
        if os.path.exists(bak):
            os.remove(bak)


def process_pdf(src, dst, reg):
    """In-place content-stream rewrite first (keeps text order), then redaction for leftovers + metadata."""
    import os
    tmp = dst + ".inplace.pdf"
    try:
        from pdfinplace import rewrite_pdf_inplace
        ip = rewrite_pdf_inplace(src, tmp, reg)
        st = _process_pdf(tmp, dst, reg)
        st["inplace"] = ip.get("inplace", 0)
        _deep(dst, reg, st)
        _ocr(dst, reg, st)
        return st
    except Exception:
        st = _process_pdf(src, dst, reg)
        _deep(dst, reg, st)
        _ocr(dst, reg, st)
        return st
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _process_pdf(src, dst, reg):
    stats = {"text_hits": 0, "meta_hits": 0, "pages": 0, "error": None}
    doc = pymupdf.open(src)
    if doc.needs_pass:
        doc.close()
        raise ValueError("encrypted")
    try:
        for page in doc:
            stats["pages"] += 1
            orig_crop = None
            try:                                   # offset CropBox shifts redaction coordinates: align, restore later
                if page.cropbox != page.mediabox:
                    orig_crop = pymupdf.Rect(page.cropbox)
                    page.set_cropbox(page.mediabox)
            except Exception:
                orig_crop = None
            try:
                _process_page(page, reg, stats)
            finally:
                if orig_crop is not None:
                    try:
                        page.set_cropbox(orig_crop)
                    except Exception:
                        pass
        meta = doc.metadata or {}
        new_meta = {}
        for k, v in meta.items():
            if isinstance(v, str) and v:
                nv = reg.replace_field(v) if k in ("author", "keywords", "subject") else reg.replace_text(v)
                if nv != v:
                    stats["meta_hits"] += 1
                new_meta[k] = nv
        doc.set_metadata({k: new_meta.get(k, "") for k in ("author", "title", "subject", "keywords", "creator",
                                                         "producer", "creationDate", "modDate")})
        xmp = doc.get_xml_metadata()
        if xmp:
            nx = reg.replace_text(xmp)
            if nx != xmp:
                doc.set_xml_metadata(nx); stats["meta_hits"] += 1
        toc = doc.get_toc(simple=False)
        if toc:
            nt = [[lvl, reg.replace_text(title), pg, *rest] for lvl, title, pg, *rest in toc]
            if nt != toc:
                try:
                    doc.set_toc(nt)
                except Exception:              # odd destination dicts (e.g. tuple "to" points): simple form
                    try:
                        doc.set_toc([[lvl, title, pg] for lvl, title, pg, *_ in nt])
                    except Exception:
                        pass
        for i in range(doc.embfile_count()):
            info = doc.embfile_info(i)
            name = info.get("filename", "")
            nn = reg.replace_text(name)
            if nn != name:
                doc.embfile_upd(i, filename=nn, ufilename=nn); stats["meta_hits"] += 1
        stats["meta_hits"] += _rewrite_uris(doc, reg)
        doc.save(dst, garbage=3, deflate=True)
    finally:
        doc.close()
    return stats
