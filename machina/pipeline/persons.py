"""Find person names anywhere in PDF text: a known first name followed by a capitalised surname.

    python persons.py FOCUS_DIR persons.json

Counts each full name once per PDF. Surnames that are common words or engineering terms are rejected later
in build_identities.
"""
import collections, json, multiprocessing as mp, os, re, sys

import pymupdf
import gender_guesser.detector as gd

pymupdf.TOOLS.mupdf_display_errors(False)
DET = gd.Detector(case_sensitive=False)
NAME = re.compile(r"\b([A-ZÀ-Ý][a-zà-ÿ]{1,14})[ \t]+((?:[A-ZÀ-Ý]\.[ \t]?)?[A-ZÀ-Ý][a-zà-ÿ'’]{2,20}(?:[- ][A-ZÀ-Ý][a-zà-ÿ'’]{2,20})?)\b")


NAME_UP = re.compile(r"\b([A-ZÀ-Ý]{2,14})[ \t]+([A-ZÀ-Ý]{3,20}(?:[ \t]+[A-ZÀ-Ý]{3,20})?)\b")


def first_name(tok):
    return DET.get_gender(tok) in ("male", "female", "mostly_male", "mostly_female", "andy")


def scan(path):
    out = set()
    try:
        d = pymupdf.open(path)
        text = "\n".join(d[i].get_text() for i in range(min(d.page_count, 6)))
        meta = " ".join(str(v) for v in (d.metadata or {}).values())
        d.close()
    except Exception:
        return []
    for m in NAME.finditer(text + "\n" + meta):
        if first_name(m.group(1)):
            out.add(f"{m.group(1)} {m.group(2)}")
    for m in NAME_UP.finditer(text):                    # MARTIN GUILLERMO RAIMONDEZ
        if first_name(m.group(1).title()) and len(m.group(1)) >= 3:
            out.add(f"{m.group(1)} {m.group(2)}")
    return list(out)


def main():
    root, out = sys.argv[1:3]
    pdfs = [os.path.join(a, f) for a, _, fs in os.walk(root) for f in fs if f.lower().endswith(".pdf")]
    c = collections.Counter()
    with mp.Pool(int(os.environ.get("PROCS", 2))) as pool:
        for names in pool.imap_unordered(scan, pdfs, chunksize=16):
            c.update(names)
    json.dump(dict(c.most_common()), open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(len(c), c.most_common(80))


if __name__ == "__main__":
    main()
