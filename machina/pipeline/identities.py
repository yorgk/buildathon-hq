"""Identity registry: which strings are identities, and the one pseudonym each gets.

An identity has a type and a canonical form. All its variants (case, spacing, separators) map to one
pseudonym, and different identities always get different pseudonyms (checked on registration).

identities.json (private, never uploaded) looks like:
    [{"type": "org", "canonical": "COSMIIC", "variants": ["COSMIIC", "COSMIIC-Inc", "Cosmiic"]}, ...]
"""
import hashlib, json, re

SURNAMES = """Abel Adler Ames Arden Baird Banks Barlow Baxter Bell Benson Blake Bloom Boyd Brandt Brook Burke Byrne Cade Calder
Carver Chase Clay Cole Conrad Crane Cross Dale Dalton Dane Darcy Dean Doyle Drake Dunn Eaton Ellis Elton Emery Evans Falk Faye Fenn
Finch Fisher Flint Ford Foster Frost Gale Garner Gibbs Glenn Grant Gray Greer Hale Hall Halden Hardy Harlow Hayes Hollis Holt Hood
Hughes Hunt Irwin Ives Jarvis Kane Keane Kemp Kent Kerr Knox Lacey Lane Larkin Lang Law Lowe Lynch Lyon Mace Marsh Mason Meyer Miles
Moore Morse Nash Neal Noble Nolan North Oakes Owen Page Parr Payne Pike Pratt Price Quinn Rand Reed Reeve Rhodes Riley Rowe Ryan Sage
Shaw Sloan Stark Stone Swift Tate Thorne Todd Tracy Tuck Vance Vane Wade Walsh Ward Webb Wells West Wilde Wolfe Wren Yates York Ziegler
Ashford Bellamy Blackwood Carrington Donovan Fairbanks Galloway Hartwell Kensington Lancaster Merriweather Pemberton Remington
Sutherland Thornbury Whitmore Abernathy Beauchamp Crawford Ellingham Fitzgerald Harrington Montgomery Stanhope Wainwright
Al Bo Cy Ed Jo Li Ty Ro Bea Cal Dax Eli Fay Gus Hal Ike Jed Kit Lou Max Ned Oli Pam Rex Sal Ted Uma Val Wes Zed""".split()

PREFIX = {
    "person": "Person",
    "org": "Org",
    "user": "user",
    "host": "HOST",
    "project": "Project",
    "code": "PRJ",
}


def norm(s):
    """Canonical comparison key: case-insensitive, separators collapsed."""
    return re.sub(r"[\s_\-.]+", " ", s.strip()).casefold()


class Registry:
    def __init__(self):
        self.by_key = {}        # norm(variant) -> identity dict
        self.items = []
        self.used = set()

    def add(self, typ, canonical, variants=(), scope=None):
        key = norm(canonical)
        if key in self.by_key:
            ident = self.by_key[key]
        else:
            ident = {"type": typ, "canonical": canonical, "variants": set(), "pseudonym": None, "scope": "global"}
            ident["pseudonym"] = self._pseudonym(typ, canonical)
            self.items.append(ident)
            self.by_key[key] = ident
        if scope and not (scope == "field" and ident.get("scope") == "global" and key in self.by_key and ident["variants"]):
            ident["scope"] = scope
        for v in (canonical, *variants):
            ident["variants"].add(v)
            self.by_key.setdefault(norm(v), ident)
        return ident

    def _pseudonym(self, typ, canonical):
        """Deterministic, unique, and the same length as the original whenever possible.

        Same length keeps PDF text inside its box and lets binary (OLE) files be rewritten in place.
        """
        L = len(canonical)
        h = int(hashlib.sha256(f"{typ}|{norm(canonical)}".encode()).hexdigest(), 16)
        for extra in range(0, 4):            # last resort: allow the pseudonym to grow a little
            for k in range(400):
                n = (h >> (k % 200)) % 10 ** 7 + k
                p = self._shape(typ, n, L + extra, canonical)
                if p not in self.used:
                    self.used.add(p)
                    return p
        raise RuntimeError("no free pseudonym for " + canonical)

    @staticmethod
    def _name_shape(n, canonical):
        """Same-shape fake name: each letter run replaced by a fake name of the same length and case."""
        def word(length, seed):
            pool = [w for w in SURNAMES if len(w) == length]
            if pool and (seed // 7) % 3 != 0:
                return pool[seed % len(pool)]
            cons, vow = "bcdfghklmnprstvz", "aeiou"
            x = seed * 2654435761 + length
            out = []
            for i in range(length):
                x = (x * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
                out.append((cons if i % 2 == 0 else vow)[(x >> 33) % (16 if i % 2 == 0 else 5)])
            return "".join(out)
        out, k = [], 0
        for tok in re.findall(r"[^\W\d_]+|[\W\d_]+", canonical):
            if re.fullmatch(r"[^\W\d_]+", tok):
                w = chr(65 + (n >> k) % 26) if len(tok) == 1 else word(len(tok), n // (k + 1) + k * 7919)
                w = w.upper() if tok.isupper() and len(tok) > 1 else (w.lower() if tok.islower() else w[:1].upper() + w[1:].lower())
                out.append(w); k += 1
            else:
                out.append(tok)
        return "".join(out)

    @staticmethod
    def _shape(typ, n, L, canonical):
        digits = str(n)
        if typ == "email":
            local = ("user" + digits)
            p = local + "@example.com"
            return p
        if typ == "domain":
            return f"org{digits}.example.com"
        if typ == "part":                      # part/drawing numbers: same shape (letters->letters, digits->digits)
            import hashlib as _h
            x = int(_h.sha256(f"{n}|{canonical}".encode()).hexdigest(), 16)
            out = []
            for ch in canonical:
                x = (x * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
                r = x >> 40
                if ch.isdigit():
                    out.append(str(r % 10))
                elif "a" <= ch.lower() <= "z":
                    c2 = chr(65 + r % 26)
                    out.append(c2.lower() if ch.islower() else c2)
                elif ch.isalpha():                 # CJK etc: keep as is (part numbers rarely contain it)
                    out.append(ch)
                else:
                    out.append(ch)
            p = "".join(out)
            return p if p.casefold() != canonical.casefold() else p[::-1]
        if typ == "code":                      # project codes like NNP: same length, letters only, keep case
            letters = "".join(chr(65 + (n // 26 ** i) % 26) for i in range(max(L, 2)))
            return letters.lower() if canonical.islower() else letters
        if typ == "person" and re.search(r"[^\W\d_]{2,}", canonical) and L <= 40:
            return Registry._name_shape(n, canonical)
        words = {"person": "Person ", "org": "Org ", "project": "Project ", "user": "user", "host": "HOST-"}
        stem = words.get(typ, "Entity ")
        if L >= len(stem) + 4:                  # e.g. "Diego Saavedra" -> "Person 4123" (never longer)
            room = min(L - len(stem), 4)
            return stem + digits[-room:].rjust(room, "0")
        short = {"person": "P", "org": "O", "project": "J", "user": "u", "host": "H"}.get(typ, "E")
        room = max(L - 1, 1)
        return short + digits[-room:].rjust(room, "0")

    def replace_field(self, value):
        """A whole metadata value (PDF author, OLE account): exact identity, HOST\\user (HOST), or free text."""
        v = value.strip()
        ident = self.lookup(v)
        if ident:
            return ident["pseudonym"]
        m = re.match(r"^([^\\]+)\\([^()]+?)\s*(?:\(([^)]*)\))?$", v)
        if m:
            def sub(x):
                i = self.lookup(x) if x else None
                return i["pseudonym"] if i else x
            host, user, host2 = m.group(1), m.group(2).strip(), m.group(3)
            out = f"{sub(host)}\\{sub(user)}"
            return out + (f" ({sub(host2)})" if host2 else "")
        return self.replace_text(value)

    def fixed(self, ident, length):
        """Pseudonym padded with spaces to an exact length, for in-place binary rewrites."""
        p = ident["pseudonym"]
        return p[:length] if len(p) >= length else p + " " * (length - len(p))

    def lookup(self, s):
        return self.by_key.get(norm(s))

    def save(self, path):
        out = [{"type": i["type"], "canonical": i["canonical"], "variants": sorted(i["variants"]),
                "pseudonym": i["pseudonym"], "scope": i.get("scope", "global")} for i in self.items]
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    @classmethod
    def load(cls, path):
        r = cls()
        for i in json.load(open(path, encoding="utf-8")):
            key = norm(i["canonical"])
            if key not in r.by_key and i.get("pseudonym"):
                ident = {"type": i["type"], "canonical": i["canonical"], "variants": set(), "pseudonym": i["pseudonym"],
                         "scope": i.get("scope", "global")}
                r.items.append(ident); r.by_key[key] = ident; r.used.add(i["pseudonym"])
                for v in i["variants"]:
                    ident["variants"].add(v); r.by_key.setdefault(norm(v), ident)
                continue
            ident = r.add(i["type"], i["canonical"], i["variants"], i.get("scope", "global"))
        return r

    def patterns(self):
        """(compiled regex, pseudonym) pairs, longest variants first, matching on word boundaries."""
        pairs = []
        for i in self.items:
            for v in i["variants"]:
                if len(v) >= 3:
                    pairs.append((v, i["pseudonym"]))
        pairs.sort(key=lambda p: -len(p[0]))
        out = []
        for v, p in pairs:
            body = re.escape(v)
            out.append((re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.IGNORECASE), p, v))
        return out

    def automaton(self):
        """Aho-Corasick over casefolded variants (len >= 3): one pass per text, any number of identities."""
        if getattr(self, "_ac", None) is None:
            import ahocorasick
            A = ahocorasick.Automaton()
            for i in self.items:
                if i.get("scope", "global") != "global":
                    continue
                for v in i["variants"]:
                    if len(v) >= 3:
                        k = v.casefold()
                        if len(k) == len(v):           # keep offsets aligned with the original text
                            A.add_word(k, (len(k), i))
            if len(A):
                A.make_automaton()
            self._ac = A
        return self._ac

    def compiled(self):  # kept for compatibility
        return self.automaton()

    def _matches(self, text):
        A = self.automaton()
        if not len(A):
            return []
        low = text.casefold()
        if len(low) != len(text):
            low = text.lower() if len(text.lower()) == len(text) else text
        found = []
        for end, (n, ident) in A.iter(low):
            start = end - n + 1
            b = text[start - 1] if start > 0 else " "
            a = text[end + 1] if end + 1 < len(text) else " "
            a2 = text[end + 2] if end + 2 < len(text) else " "
            left_ok = not b.isalnum() or (b.islower() and text[start].isupper())          # fooBCN3D
            right_ok = not a.isalnum() or (a.isupper() and a2.islower() and n >= 4)       # BCN3DSigma
            if left_ok and right_ok:
                found.append((start, end + 1, ident))
        found.sort(key=lambda t: (t[0], -(t[1] - t[0])))
        out, last = [], -1
        for st, en, ident in found:                     # leftmost-longest, no overlaps
            if st >= last:
                out.append((st, en, ident)); last = en
        return out

    def replace_text(self, text):
        ms = self._matches(text)
        if not ms:
            return text
        parts, pos = [], 0
        for st, en, ident in ms:
            parts.append(text[pos:st]); parts.append(ident["pseudonym"]); pos = en
        parts.append(text[pos:])
        return "".join(parts)

    def find(self, text):
        """[(matched string, identity)] for every identity occurrence in text."""
        return [(text[st:en], ident) for st, en, ident in self._matches(text)]
