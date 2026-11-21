"""Identity registry: which strings are identities, and the one pseudonym each gets.

An identity has a type and a canonical form. All its variants (case, spacing, separators) map to one
pseudonym, and different identities always get different pseudonyms (checked on registration).

identities.json (private, never uploaded) looks like:
    [{"type": "org", "canonical": "COSMIIC", "variants": ["COSMIIC", "COSMIIC-Inc", "Cosmiic"]}, ...]
"""
import hashlib, json, re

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
    def _shape(typ, n, L, canonical):
        digits = str(n)
        if typ == "email":
            local = ("user" + digits)
            p = local + "@example.com"
            return p
        if typ == "domain":
            return f"org{digits}.example.com"
        if typ == "code":                      # project codes like NNP: same length, letters only, keep case
            letters = "".join(chr(65 + (n // 26 ** i) % 26) for i in range(max(L, 2)))
            return letters.lower() if canonical.islower() else letters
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
            if not b.isalnum() and not a.isalnum():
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
