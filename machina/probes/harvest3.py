import json, re, collections, sys
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry, norm
reg = Registry.load('/home/user/mach/p2/identities_v5.json'); reg.compiled()
known = set(reg.by_key)
URL = re.compile(r'(?:https?://)?((?:[a-z0-9-]+\.)+(?:com|org|net|de|fr|uk|it|es|nl|ch|at|be|se|no|dk|fi|pl|cz|jp|cn|kr|in|edu|gov|io|co|us|ca|au|br|mx|ar|pt|ru|eu|info|biz|tw|hk|sg|nz|ie|il|tr|gr|hu|ro|sk|si|hr|lt|lv|ee|me|tv|cc|ai|dev|tech|xyz|science))\b', re.I)
ALLOW = {'w3.org','www.w3.org','creativecommons.org','gnu.org','www.gnu.org','opensource.org','adobe.com','ns.adobe.com','purl.org','iso.org','www.iso.org','example.com','wikipedia.org','en.wikipedia.org','xml.org','ietf.org'}
CORP = re.compile(r"(?<![\w&])((?:[A-Z][\w&'\-]*\.?\s){0,3}[A-Z][\w&'\-]*,?\s(?:Inc|GmbH|Ltd|LLC|AG|Corp|Corporation|Company|B\.V|S\.L|S\.r\.l|Pty|KG|Limited|S\.A\.S|SAS|SpA|S\.p\.A|Oy|AB|A/S|Co\.,?\s?Ltd)\b\.?)")
STOP = set('THE A AN AND OF FOR TO IN ON BY WITH SIZE SCALE SHEET MATERIAL DATE REV TITLE NOTES NOTE DRAWN CHECKED APPROVED UNLESS ALL CRITICAL COMPRESSED NONE REF DIMENSION DIMENSIONS ASSEMBLY PART TOLERANCES FINISH QTY ITEM DESCRIPTION STEEL ALUMINUM WEIGHT General'.upper().split())
doms = collections.Counter(); corps = collections.Counter(); proj_tok = collections.defaultdict(set); fam = collections.defaultdict(lambda: collections.defaultdict(set))
DATE=re.compile(r'^(19|20)\d\d[-_.]?\d\d[-_.]?\d\d$|^\d\d[-_./]\d\d[-_./](19|20)?\d\d$')
for l in open('/home/user/mach/ana/orig.jsonl'):
    r = json.loads(l); t = r.get('text', '') + '\n' + '\n'.join(map(str, r.get('meta', {}).values()))
    proj = '/'.join(r['path'].split('/')[:3])
    for m in URL.finditer(t):
        d = m.group(1).lower().strip('.')
        if d in ALLOW or any(d.endswith('.' + a) for a in ALLOW) or len(d) < 5: continue
        doms[d] += 1
    for line in t.split('\n'):
        for m in CORP.finditer(line):
            c = m.group(1).strip().rstrip(',')
            words = re.findall(r"[A-Za-z][\w&'\-]*", c)
            if words and words[0].upper() not in STOP and len(c) >= 6 and not all(w.upper() in STOP for w in words[:-1]):
                corps[c] += 1
    for tok in set(re.findall(r'[A-Za-z0-9][A-Za-z0-9._\-]{4,}[A-Za-z0-9]', t)):
        if DATE.match(tok): continue
        nd = sum(ch.isdigit() for ch in tok); nl = sum(ch.isalpha() for ch in tok)
        if nd >= 3 and nl >= 2 and re.search(r'[-_.]', tok) and not re.search(r'\d[xX]\d', tok):
            pre = re.match(r'([A-Za-z]{2,}[A-Za-z0-9]*?)(?=[-_.]?\d)', tok)
            if pre: fam[pre.group(1).upper()][proj].add(tok)
# families: prefix used by <=2 projects, >=3 distinct tokens in a project
fams = {}
for pre, byproj in fam.items():
    if len(byproj) > 2 or len(pre) < 2: continue
    toks = set().union(*byproj.values())
    if len(toks) >= 3 and pre not in ('IO', 'PIN', 'GPIO', 'NEMA', 'AWG', 'SOT', 'SOIC', 'QFN', 'TSSOP', 'LQFP', 'DSBC', 'MIL', 'STD', 'DOD', 'NASA', 'SCHEIBE', 'SENK', 'VIEW', 'LINK', 'AXIS', 'BODY', 'SKETCH', 'PART', 'PLANE', 'DETAIL', 'SECTION', 'SHEET', 'REV', 'ISO', 'DIN', 'IEC', 'ANSI', 'ASME', 'EN', 'GB', 'UNC', 'UNF', 'XL', 'MX', 'XT', 'JST', 'HR', 'RS', 'USB', 'LED', 'DC', 'AC', 'PWR', 'GND', 'VCC', 'NC', 'DAC', 'ADC', 'CH', 'TP', 'SW', 'FB', 'J', 'P', 'U', 'R', 'C', 'D', 'L', 'Q'):
        for tk in toks: fams[tk] = pre
new_dom = [d for d in doms if norm(d) not in known]
new_corp = [c for c, n in corps.items() if norm(c) not in known]
new_fam = [t for t in fams if norm(t) not in known]
json.dump({'domain': sorted(new_dom), 'org': sorted(new_corp), 'part': sorted(new_fam)}, open('/home/user/mach/p2/harvest3.json', 'w'), indent=0, ensure_ascii=False)
print(len(new_dom), len(new_corp), len(new_fam))
print(sorted(new_dom)[:80]); print(sorted(new_corp)[:120])
fc = collections.Counter(fams[t] for t in new_fam); print(fc.most_common(60))
