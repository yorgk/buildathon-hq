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


def _relink(page, links):
    """Redaction drops links that overlap redacted text: remove all, re-insert with rewritten targets."""
    try:
        for l in page.get_links():
            page.delete_link(l)
        for l in links:
            l = {k: v for k, v in l.items() if k not in ("xref", "id")}
            page.insert_link(l)
    except Exception:
        pass


def process_pdf(src, dst, reg):
    stats = {"text_hits": 0, "meta_hits": 0, "pages": 0, "error": None}
    doc = pymupdf.open(src)
    if doc.needs_pass:
        doc.close()
        raise ValueError("encrypted")
    try:
        for page in doc:
            stats["pages"] += 1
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
            hits = reg.find(text)
            if not hits:
                if any(l.get("uri") for l in links):
                    _relink(page, links)
                continue
            todo = []
            for found, ident in {(f, id(i)): (f, i) for f, i in hits}.values():
                for quad in page.search_for(found, quads=True):
                    todo.append((quad, ident["pseudonym"]))
            if not todo:
                continue
            for quad, _ in todo:
                page.add_redact_annot(quad.rect, fill=None, cross_out=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                  text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            _relink(page, links)
            for quad, pseudo in todo:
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
                doc.set_toc(nt)
        for i in range(doc.embfile_count()):
            info = doc.embfile_info(i)
            name = info.get("filename", "")
            nn = reg.replace_text(name)
            if nn != name:
                doc.embfile_upd(i, filename=nn, ufilename=nn); stats["meta_hits"] += 1
        doc.save(dst, garbage=3, deflate=True)
    finally:
        doc.close()
    return stats
