"""Text-less PDF pages (scans, vector-lettered drawings): OCR the rendered page, find identities, cover each hit
with an opaque white box on top and write the pseudonym inside it as real text."""
import os
import pymupdf

os.environ.setdefault("OMP_THREAD_LIMIT", "1")    # tesseract: one thread per page (we parallelise by file)
DPI = 200
MAX_PX = 3500                                     # cap the rendered size: A0 sheets at 200 dpi take minutes
TIMEOUT = 60                                      # seconds per page; on timeout the page is left as is


def _lines(img):
    import pytesseract
    d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, timeout=TIMEOUT)
    lines = {}
    for i, w in enumerate(d["text"]):
        if not w.strip():
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append((w, d["left"][i], d["top"][i], d["width"][i], d["height"][i]))
    return lines.values()


def ocr_redact_page(page, reg, max_chars=30):
    if len(page.get_text().strip()) >= max_chars:
        return 0
    from PIL import Image
    dpi = min(DPI, MAX_PX * 72.0 / max(page.rect.width, page.rect.height, 1))
    pix = page.get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    scale = 72.0 / dpi
    m = page.derotation_matrix
    hits = 0
    try:
        lines = list(_lines(img))
    except RuntimeError:                          # tesseract timeout
        return 0
    for words in lines:
        text, spans, pos = "", [], 0
        for w in words:
            if text:
                text += " "; pos += 1
            spans.append((pos, pos + len(w[0]), w)); text += w[0]; pos += len(w[0])
        for st, en, ident in reg._matches(text):
            ws = [w for a, b, w in spans if a < en and b > st]
            if not ws:
                continue
            x0 = min(w[1] for w in ws); y0 = min(w[2] for w in ws)
            x1 = max(w[1] + w[3] for w in ws); y1 = max(w[2] + w[4] for w in ws)
            r = pymupdf.Rect(x0 * scale - 1, y0 * scale - 1, x1 * scale + 1, y1 * scale + 1) * m
            page.draw_rect(r, color=None, fill=(1, 1, 1), overlay=True)
            p = ident["pseudonym"]
            fs = max(3.0, min(r.height * 0.8, r.width / (0.55 * max(len(p), 1))))
            try:
                page.insert_text((r.x0 + 0.5, r.y1 - r.height * 0.2), p, fontsize=fs, fontname="helv",
                                 rotate=page.rotation)
            except Exception:
                pass
            hits += 1
    return hits


def ocr_redact(path, reg, max_pages=10):
    doc = pymupdf.open(path)
    try:
        if doc.needs_pass:
            return 0
        total = 0
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            total += ocr_redact_page(page, reg)
        if total:
            doc.save(path + ".ocr.pdf", garbage=1, deflate=True)
    finally:
        doc.close()
    if total:
        import os
        os.replace(path + ".ocr.pdf", path)
    return total
