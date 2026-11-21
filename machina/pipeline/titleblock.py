"""Read title-block fields spatially: the value next to (right of / below) a label like DRAWN or CHECKED.

    python titleblock.py FOCUS_DIR titleblock.json

Output {"person": {value: n_pdfs}, "project": {...}, "org": {...}, "uri_host": {...}}.
"""
import collections, json, multiprocessing as mp, os, re, sys

import pymupdf

pymupdf.TOOLS.mupdf_display_errors(False)

PERSON_LABELS = re.compile(r"(?i)^(drawn|drawn by|drw|drwn|dwn|designed|designed by|design|designer|des|checked|checked by|"
                           r"chk|chk'?d|checker|approved|approved by|appr|app'?d|eng appr\.?|mfg appr\.?|q\.?a\.?|engineer|eng|"
                           r"author|created by|creator|made by|prepared by|reviewed by|name|gez\.?|gezeichnet|gepr\.?|geprüft|"
                           r"bearb\.?|bearbeitet|norm|dibuj[oó]|dibujado|revis[oó]|revisado|aprob[oó]|aprobado|dessin[eé]|"
                           r"v[eé]rifi[eé]|approuv[eé]|disegnato|controllato|desenhou|desenhado|verificado|alumno|alumna|profesor|profesora|"
                           r"autor|autora|docente|tutor|estudiante|student|students|teacher|instructor|supervisor|"
                           r"elaborado por|realizado por|dise[ñn]ado por|revisado por|hecho por)\s*[:.]?$")
PROJECT_LABELS = re.compile(r"(?i)^(project|projekt|proyecto|projet|progetto|customer|client|kunde|company|firma|empresa)\s*[:.]?$")
NOT_VALUE = re.compile(r"(?i)^(date|datum|fecha|name|signature|sign|scale|sheet|rev|size|title|dwg|material|finish|weight|"
                       r"mass|qty|quantity|checked|drawn|approved|designed|mfg|q\.?a\.?|eng|appr|none|n/?a|-+|\.+|tbd|"
                       r"unless otherwise specified.*|standard|norm|a\d|[0-9/.\- :]+)$")
NAME_LIKE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ.'\- ]{1,38}$")
CODE_LIKE = re.compile(r"^[A-Z][A-Z0-9\-]{1,15}$")


def spans(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                t = s["text"].strip()
                if t:
                    out.append((pymupdf.Rect(s["bbox"]), t))
    return out


def neighbours(label_rect, all_spans):
    """Closest span to the right on the same line, and closest span directly below."""
    right = below = None
    rd = bd = 1e9
    h = max(label_rect.height, 4)
    for r, t in all_spans:
        if r == label_rect:
            continue
        cy, ly = (r.y0 + r.y1) / 2, (label_rect.y0 + label_rect.y1) / 2
        if abs(cy - ly) < h * 0.6 and r.x0 >= label_rect.x1 - 1:
            d = r.x0 - label_rect.x1
            if d < rd and d < h * 12:
                right, rd = t, d
        if r.y0 >= label_rect.y1 - 1 and r.x1 > label_rect.x0 - h * 2 and r.x0 < label_rect.x1 + h * 6:
            d = r.y0 - label_rect.y1
            if d < bd and d < h * 3:
                below, bd = t, d
    return [v for v in (right, below) if v]


def scan(path):
    found = []
    try:
        d = pymupdf.open(path)
        for i, page in enumerate(d):
            if i >= 3:
                break
            ss = spans(page)
            for r, t in ss:
                is_p, is_c = PERSON_LABELS.match(t), PROJECT_LABELS.match(t)
                m = re.match(r"(?i)^(drawn|designed|checked|approved|author|created|gezeichnet|dibujado|name|project)\s*(?:by)?\s*[:.]\s*(.+)$", t)
                vals = [m.group(2).strip()] if m else (neighbours(r, ss) if (is_p or is_c) else [])
                kind = "project" if (is_c or (m and m.group(1).lower() == "project")) else "person"
                for v in vals:
                    v = v.strip(" :;,")
                    if NOT_VALUE.match(v) or PERSON_LABELS.match(v) or PROJECT_LABELS.match(v):
                        continue
                    if kind == "person" and NAME_LIKE.match(v):
                        found.append(("person", v))
                    elif kind == "project" and (CODE_LIKE.match(v) or NAME_LIKE.match(v)):
                        found.append(("project", v))
            for l in page.get_links():
                u = l.get("uri") or ""
                mm = re.match(r"(?i)^(?:https?|ftp)://([^/:?#]+)", u)
                if mm:
                    found.append(("uri_host", mm.group(1).lower()))
                mm = re.match(r"(?i)^mailto:([^?]+)", u)
                if mm:
                    found.append(("email", mm.group(1)))
        d.close()
    except Exception:
        pass
    return list(set(found))       # count once per PDF


def main():
    root, out = sys.argv[1:3]
    pdfs = [os.path.join(a, f) for a, _, fs in os.walk(root) for f in fs if f.lower().endswith(".pdf")]
    agg = collections.defaultdict(collections.Counter)
    with mp.Pool(int(os.environ.get("PROCS", 2))) as pool:
        for res in pool.imap_unordered(scan, pdfs, chunksize=16):
            for k, v in res:
                agg[k][v] += 1
    json.dump({k: dict(v.most_common()) for k, v in agg.items()}, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    for k, v in agg.items():
        print(k, len(v), v.most_common(40))


if __name__ == "__main__":
    main()
