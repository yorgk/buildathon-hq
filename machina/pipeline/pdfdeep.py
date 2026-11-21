"""Hidden PDF surfaces: rewrite identity strings in every string object outside fonts (annotation contents and
titles, structure-tree /Alt /ActualText /T, form fields, file specs, OCG layer names, custom /Info keys, page
labels, named destinations), and in every XMP metadata stream (document, page, image and form level).
Named destinations stay consistent because the same deterministic replacement is applied to every string."""
import pikepdf

SKIP_TYPES = {"/Font", "/FontDescriptor", "/Encoding", "/CMap"}


def _walk(obj, reg, seen, stats, depth=0):
    if depth > 60:
        return obj
    if isinstance(obj, pikepdf.String):
        try:
            s = str(obj)
        except Exception:
            return obj
        n = reg.replace_text(s)
        if n != s:
            stats["strings"] += 1
            return pikepdf.String(n)
        return obj
    if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
        try:
            og = obj.objgen
        except Exception:
            og = (0, 0)
        if og != (0, 0):
            if og in seen:
                return obj
            seen.add(og)
        t = obj.get("/Type")
        if t is not None and str(t) in SKIP_TYPES:
            return obj
        if isinstance(obj, pikepdf.Stream) and str(obj.get("/Type", "")) == "/Metadata":
            try:
                raw = obj.read_bytes().decode("utf-8")
                new = reg.replace_text(raw)
                if new != raw:
                    obj.write(new.encode("utf-8")); stats["xmp"] += 1
            except Exception:
                pass
        for k in list(obj.keys()):
            if k in ("/Contents",) and isinstance(obj, pikepdf.Dictionary) and str(obj.get("/Type", "")) == "/Page":
                continue                                  # page content streams are handled by pdfinplace/pdfproc
            try:
                v = obj[k]
                nv = _walk(v, reg, seen, stats, depth + 1)
                if nv is not v:
                    obj[k] = nv
            except Exception:
                pass
        return obj
    if isinstance(obj, pikepdf.Array):
        for i in range(len(obj)):
            try:
                v = obj[i]
                nv = _walk(v, reg, seen, stats, depth + 1)
                if nv is not v:
                    obj[i] = nv
            except Exception:
                pass
        return obj
    return obj


def deep_rewrite(path, reg):
    stats = {"strings": 0, "xmp": 0}
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        seen = set()
        _walk(pdf.trailer, reg, seen, stats)
        for o in pdf.objects:
            if isinstance(o, (pikepdf.Dictionary, pikepdf.Stream)):
                _walk(o, reg, seen, stats)
        if stats["strings"] or stats["xmp"]:
            pdf.save(path)
    return stats
