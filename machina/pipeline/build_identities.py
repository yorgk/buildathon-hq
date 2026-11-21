"""Turn discovery candidates into identities.json (private: never uploaded, never in a public repo).

    python build_identities.py candidates.json FOCUS_DIR identities.json

Rules (deliberately conservative where a wrong replacement would break files):
  * repo owners (GitHub/GitLab/archives) -> org; web source domains -> domain
  * PDF authors: "HOST\\user (HOST)" -> host + user; other names -> person/user
  * OLE saved accounts (Author/LastAuthor/Manager/Company in the standard and Inventor summary sets)
  * emails; non-format domains from PDF text
  * organisation names with a legal suffix found in PDF text (Inc, LLC, GmbH, Ltd, S.L., University...)
  * never: software/format names, generic words, very short strings
"""
import json, multiprocessing as mp, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from identities import Registry, norm  # noqa: E402

SOFTWARE = {s.casefold() for s in """
freecad kicad autodesk solidworks inventor fusion fusion360 onshape openscad blender adobe acrobat microsoft
ptc creo siemens nx catia dassault rhino rhinoceros sketchup opencascade open cascade spatial acis parasolid
github gitlab inkscape librecad draftsight altium eagle prusaslicer prusa cura ultimaker bambu bambulab python
windows linux mac apple google chrome chromium firefox mozilla qt cairo skia ghostscript pdf excel word powerpoint
libreoffice openoffice office designspark solidedge solid edge mastercam cimatron sheetmetal mcmaster arduino
raspberry pi thingiverse grabcad onshape3d stl step iges dxf dwg svg xml json html http https www com org net
none null unknown untitled default user admin administrator owner operator guest root author name test sample
drawing part assembly sheet sheet1 model document file project folder copy new version final draft rev release
""".split()}
ABBREV = {"FIFO", "URDF", "DAQ", "OSEM", "DCC", "DCN", "ROS", "DAC", "ADC", "ATI", "SEE", "JJ", "MFG", "SIM", "PCB", "CAD", "USB", "CNC", "PLA", "ABS", "PETG", "STEP", "IGES", "DXF", "STL", "ISO", "DIN", "ANSI", "ASME",
          "BOM", "REV", "QTY", "DWG", "PDF", "LED", "MOSFET", "GPIO", "UART", "SPI", "PWM", "DC", "AC", "NTS", "TBD", "ECO"}
GENERIC_ACCOUNTS = {"administrator", "admin", "user", "owner", "operator", "guest", "root", "author", "unknown",
                    "name", "test", "pc", "default", "windows user", "utilisateur", "benutzer", "usuario", "-", "."}
FORMAT_DOMAINS = ("w3.org", "adobe.com", "purl.org", "openxmlformats.org", "microsoft.com", "schemas.", "inkscape.org",
                  "sodipodi.sourceforge.net", "creativecommons.org", "xml.org", "freecadweb.org", "freecad.org",
                  "iso.org", "ietf.org", "xmlsoap.org", "opengis.net", "khronos.org", "bambulab.com", "prusa3d.com",
                  "cairographics.org", "ghostscript.com", "apache.org", "w3c.org", "google.com", "example.com")
ORG_RX = re.compile(r"\b([A-Z][A-Za-z0-9&'’\-]+(?:[ ,]+[A-Z][A-Za-z0-9&'’\-.]+){0,5}[ ,]+(?i:Inc|LLC|L\.L\.C|Ltd|Limited|GmbH|AG|S\.?L\.?|S\.?A\.?|SAS|S\.r\.l|B\.V|Co\.,? Ltd|Corporation|Corp|Company|Institute|University|Universit[äa]t|Universidad|Laboratory|Laboratories|Lab))\b\.?")


def good(v, min_len=3):
    v = v.strip()
    k = v.casefold()
    if len(v) < min_len or k in SOFTWARE or k in GENERIC_ACCOUNTS:
        return False
    if re.fullmatch(r"[\d\W_]+", v):
        return False
    return True


from wordfreq import zipf_frequency


def common(tok):
    t = tok.casefold().strip(".,'’-")
    if tok.strip(".,'’-").isupper() and len(t) <= 6:          # acronyms: only English decides
        return zipf_frequency(t, "en") >= 3.0
    return zipf_frequency(t, "en") >= 3.0 or max(zipf_frequency(t, l) for l in ("es", "de", "fr", "it", "pt")) >= 4.0


def scope_for(typ, value):
    """global = safe to replace anywhere in text; field = only as a whole metadata/account value."""
    v = value.strip()
    toks = re.findall(r"[^\W\d_]+", v)
    if typ in ("email",):
        return "global"
    if typ == "code":
        return "global" if re.fullmatch(r"[A-Z]{3,6}", v) and not common(v) and v not in ABBREV else "field"
    if typ == "domain":
        return "global" if len(v) >= 6 and "." in v else "field"
    if len(v) < 4:
        return "field"
    if len(toks) >= 2 or re.search(r"\d", v):          # multi-part names, hostnames with digits
        if len(v) >= 6 and not re.fullmatch(r"(?i)(windows|microsoft|default|unknown|engineering)\b.*", v):
            return "global"
        return "field"
    return "field" if (toks and common(toks[0])) or len(v) < 5 else "global"


ENGINEERING = set("""polycarbonate polypropylene polyethylene acrylic acetal delrin nylon peek ptfe teflon pvc abs pla petg tpu
aluminum aluminium steel stainless brass bronze copper titanium carbon fiber fibre glass rubber silicone foam wood plywood mdf
assem assembly assy part parts drawing sheet weldment subassembly hose nozzle bracket plate housing cover lid base frame shaft
description benennung kontrolliert zeichnungsnummer gezeichnet geprueft geprüft datum wires aproved approved nam bezeichnung
material werkstoff masse menge stueckliste stückliste anodized anodised plated galvanized painted powder
coated polished brushed machined printed pulley solder bore rechteck spannstifte linie ecke kreis bohrung
schraube mutter gewinde fase radius welle lager zahnrad spring gear bearing""".split())


def caps_ok(toks):
    """All-caps name: first token a real first name not common as a word, every surname token rare everywhere."""
    import gender_guesser.detector as gd
    global _DET
    try:
        _DET
    except NameError:
        _DET = gd.Detector(case_sensitive=False)
    first, rest = toks[0], toks[1:]
    if _DET.get_gender(first.title()) not in ("male", "female", "mostly_male", "mostly_female"):
        return False
    if zipf_frequency(first.lower(), "en") >= 3.5 or max(zipf_frequency(first.lower(), l) for l in ("es", "de", "fr", "it", "pt")) >= 4.0:
        return False
    return all(len(w) >= 3 and w.upper() not in ABBREV and w.casefold() not in ENGINEERING and
               max(zipf_frequency(w.lower(), l) for l in ("en", "es", "de", "fr", "it", "pt")) < 2.8 for w in rest)


def plausible_person(v, n):
    """A title-block value that is really a person (not a label, material or part word)."""
    v = v.strip()
    if v.isupper() and len(re.findall(r"[^\W\d_]{2,}", v)) >= 2:
        return caps_ok(re.findall(r"[^\W\d_]{2,}", v))
    toks = re.findall(r"[^\W\d_]+", v)
    if not toks or len(v) < 3 or re.search(r"\d", v) or any(t.casefold() in ENGINEERING for t in toks):
        return False
    if re.search(r"[a-z][A-Z]", v):                           # CamelCase -> part/file words
        return False
    if re.fullmatch(r"[A-Z]\.\s?[A-Za-z][A-Za-z'\-]{2,}", v):   # L. Spruyt, S.Koch, J.MOSKWA
        return not common(toks[-1])
    if 2 <= len(toks) <= 4 and all(t[:1].isupper() for t in toks):
        return not common(toks[-1]) and not all(common(t) for t in toks)
    if len(toks) == 1 and n >= 3:
        t = toks[0]
        rare = max(zipf_frequency(t.lower(), l) for l in ("en", "de", "es", "fr", "it", "pt")) < 2.5
        return rare and len(t) >= 4 and (t.isupper() or t.islower() or n >= 5)
    return False


def clean_org(o):
    o = re.sub(r"^(?:copyright|the|at|by|and|of|for)\s+", "", o.strip(), flags=re.I).strip(" ,.")
    toks = o.split()
    while len(toks) > 2 and common(toks[0]):          # "IN WRITING BY LIGO LABORATORY" -> "LIGO LABORATORY"
        toks = toks[1:]
    return " ".join(toks)


def pdf_orgs(path):
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        d = pymupdf.open(path)
        text = "\n".join(d[i].get_text() for i in range(min(d.page_count, 4)))
        d.close()
    except Exception:
        return []
    return [m.group(1).strip(" ,.") for m in ORG_RX.finditer(text)]


def main():
    cand_path, focus, out = sys.argv[1:4]
    c = json.load(open(cand_path, encoding="utf-8"))
    reg = Registry()
    why = {}

    SUFFIX = r"[\s,_-]+(?:Inc|LLC|L\.L\.C|Ltd|Limited|GmbH|AG|S\.?L|S\.?A|SAS|S\.r\.l|B\.V|Co\.?,? ?Ltd|Corporation|Corp|Company|Laboratory|Laboratories|Lab|Labs|Institute|Technologies|Technology)\.?$"

    def add(typ, value, src, variants=()):
        value = value.strip()
        if not good(value):
            return
        if typ == "org" and re.search(SUFFIX, value, flags=re.I):
            base = re.sub(SUFFIX, "", value, flags=re.I).strip(" ,.-_")
            suf = value[len(base):].strip(" ,.-_")
            variants = list(variants) + [f"{base} {suf}", f"{base}, {suf}", f"{base}, {suf}.", f"{base} {suf}.",
                                          f"{base} {suf}".upper(), f"{base}, {suf}".upper(), f"{base}, {suf}.".upper()]
        if typ == "org":
            head = re.sub(SUFFIX, "", value, flags=re.I).strip(" ,.-_")
            if head != value and len(head) >= 4 and " " not in head and not common(head) and head.casefold() not in SOFTWARE:
                variants = list(variants) + [head]
        sc = ("global" if len(value) >= 4 else "field") if src in ("repo_owner", "web_domain", "ole_company", "pdf_org_suffix") \
            else scope_for(typ, value)
        reg.add(typ, value, [v for v in variants if good(v)], sc)
        why.setdefault(src, 0); why[src] += 1

    for owner in list(c.get("github_owner", {})) + list(c.get("gitlab_owner", {})) + list(c.get("archive_owner", {})):
        add("org", owner, "repo_owner", [owner.replace("-", " "), owner.replace("_", " ")])
    for dom in c.get("web_domain", {}):
        add("domain", dom, "web_domain", [dom[4:]] if dom.startswith("www.") else [])
    for author, n in c.get("pdf:author", {}).items():
        m = re.match(r"^\s*([^\\]+)\\([^()]+?)\s*(?:\(([^)]*)\))?\s*$", author)
        if m:
            add("host", m.group(1), "pdf_author_host", [m.group(3) or ""])
            add("user", m.group(2), "pdf_author_user")
        elif re.search(r"[A-Za-z]", author) and not any(s in author.casefold() for s in ("solidworks", "autodesk", "microsoft", "adobe", "pscript", "inventor")):
            add("person" if " " in author.strip() else "user", author, "pdf_author")
    for key, vals in c.items():
        if not key.startswith("ole:"):
            continue
        stream, pid = key.split(":")[1], key.split(":")[2]
        if (stream in ("SummaryInformation", "Zrxrt4arFafyu34gYa3l3ohgHg") and pid in ("4", "8")) or \
                (stream == "Qz4dgm1gRjudbpksAayal4qdGf" and pid == "16") or \
                (stream == "PypkizqiUjudbposAayal4qdGf" and pid in ("41", "10", "42", "43", "13", "14", "44")):
            for v in vals:
                add("user", v, "ole_account")
        if stream == "DocumentSummaryInformation" and pid == "15":
            for v in vals:
                add("org", v, "ole_company")
        if stream == "DocumentSummaryInformation" and pid == "14":
            for v in vals:
                add("person", v, "ole_manager")
    for e in c.get("email", {}):
        if not any(f in e.casefold() for f in FORMAT_DOMAINS) and re.search(r"\.[a-z]{2,}$", e.casefold()):
            add("email", e, "email")
    for dom in c.get("domain", {}):
        if not any(f in dom for f in FORMAT_DOMAINS) and dom.count(".") >= 1:
            add("domain", dom, "pdf_domain", [dom[4:]] if dom.startswith("www.") else [])
    pdfs = [os.path.join(d, f) for d, _, fs in os.walk(focus) for f in fs if f.lower().endswith(".pdf")]
    with mp.Pool(4) as pool:
        counts = {}
        for orgs in pool.imap_unordered(pdf_orgs, pdfs, chunksize=16):
            for o in orgs:
                counts[o] = counts.get(o, 0) + 1
    for o, n in counts.items():
        o = clean_org(o)
        head = re.split(r"(?i)[ ,]+(?:Inc|LLC|L\.L\.C|Ltd|Limited|GmbH|AG|S\.?L|S\.?A|SAS|S\.r\.l|B\.V|Co|Corporation|Corp|Company|Institute|University|Universit[äa]t|Universidad|Laboratory|Laboratories|Lab)\b", o)[0]
        words = re.findall(r"[^\W\d_]+", head)
        if len(o) <= 80 and "," not in head and words and any(not common(w) for w in words):
            add("org", o, "pdf_org_suffix")
    for v, n in c.get("pdf_text:copyright", {}).items():
        holder = re.split(r"\s+[—–-]\s+|(?i:\s*licen[cs]|\s*all rights|\s*\(|,\s*\d{4}|\.\s)", v)[0].strip(" ,.:")
        holder = re.sub(r"(?i)^(by|©|\(c\)|copyright)[:\s]+", "", holder).strip(" ,.:")
        toks = re.findall(r"[^\W\d_]+", holder)
        if 1 <= len(toks) <= 6 and len(holder) >= 4 and not all(common(t) for t in toks) and holder[:1].isupper():
            has_legal = re.search(r"(?i)\b(inc|llc|ltd|gmbh|corp|company|university|institute|lab)", holder)
            add("org" if has_legal or len(toks) == 1 else "person", holder, "copyright_holder")
    pp = os.path.join(os.path.dirname(os.path.abspath(cand_path)), "persons.json")
    if os.path.exists(pp):
        import unicodedata
        def strip_acc(x):
            return "".join(ch for ch in unicodedata.normalize("NFKD", x) if not unicodedata.combining(ch))
        for full, n in json.load(open(pp, encoding="utf-8")).items():
            toks = full.split()
            first, rest = toks[0], [t for t in toks[1:] if not re.fullmatch(r"[A-ZÀ-Ý]\.", t)]
            if not rest or zipf_frequency(first.lower(), "en") >= 5.0:
                continue
            words = [w for t in rest for w in re.split(r"[-’']", t) if w]
            if any(w.casefold() in SOFTWARE or w.casefold() in ENGINEERING for w in words + [first]):
                continue
            last = words[-1].lower()
            if first.casefold() in {"fügen", "weisen", "eine", "alle", "the", "general", "free", "line", "side", "key", "da",
                                    "silver", "bore", "ecke", "linie"}:
                continue
            if max(zipf_frequency(last, l) for l in ("de", "es", "fr", "it")) >= 3.3 and n < 10:
                continue
            if not (n >= 10 and zipf_frequency(last, "en") < 4.5) and (zipf_frequency(last, "en") >= 3.2 or max(zipf_frequency(last, l) for l in ("de", "es", "fr", "it")) >= 4.5):
                continue
            if full.isupper():                                  # all-caps: much stricter (DIN ISO, CAJA REDUCTORA...)
                if len(first) < 3 or not caps_ok([first] + words):
                    continue
            surname = " ".join(rest)
            variants = {full, strip_acc(full), f"{first[0]}. {surname}", f"{first[0]}.{surname}",
                        strip_acc(f"{first[0]}. {surname}"), full.upper(), strip_acc(full).upper()}
            if len(surname) >= 6 and " " not in surname and not common(surname):
                variants.add(surname)                         # rare surname alone (title blocks: "Pallarés")
            add("person", full, "pdf_person_name", sorted(variants))
    tb_path = os.path.join(os.path.dirname(os.path.abspath(cand_path)), "titleblock.json")
    if os.path.exists(tb_path):
        tb = json.load(open(tb_path, encoding="utf-8"))
        for v, n in tb.get("person", {}).items():
            if plausible_person(v, n):
                add("person", v, "titleblock_person")
        for v, n in tb.get("project", {}).items():
            toks = re.findall(r"[^\W\d_]+", v)
            if toks and not all(common(t) for t in toks) and len(v) >= 3:
                add("code" if re.fullmatch(r"[A-Z]{2,5}", v) else "project", v, "titleblock_project")
        for h in tb.get("uri_host", {}):
            if not any(f in h for f in FORMAT_DOMAINS) and h.count(".") >= 1:
                add("domain", h, "link_host", [h[4:]] if h.startswith("www.") else [])
        for e in tb.get("email", {}):
            e = e.lstrip("/").replace("%40", "@")
            if "@" in e:
                add("email", e, "link_email")
    DEMOTE = {"winder", "user32", "etude", "staff1", "menlo", "admin1", "user1", "user2"}
    DROP = {"undertakes"}
    reg.items = [i for i in reg.items if i["canonical"].casefold() not in DROP]
    for i in reg.items:
        if i["canonical"].casefold() in DEMOTE:
            i["scope"] = "field"
    reg.save(out)
    print("identities:", len(reg.items), why)


if __name__ == "__main__":
    main()
