import json, re, sys, collections
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry, norm
from wordfreq import zipf_frequency as z
reg = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt18_pdf.json')
known = set(reg.by_key)
OWN = re.compile(r"(?:PROPERTY\s+OF|PROPRIETARY(?:\s+INFORMATION)?(?:\s+AND\s+PROPERTY)?\s+OF|PERMISSION\s+OF|©|\(C\)|COPYRIGHT(?:\s*©)?(?:\s*\d{4}(?:-\d{4})?)?(?:\s+BY)?)\s+(?:THE\s+)?([A-Z][A-Za-z0-9&.' -]{2,60}?)(?=\s*(?:[.;,:]\s|\.$|$|\n|ALL RIGHTS|IT SHALL|ANY|AND IS|IS ))", re.I)
orgs = collections.Counter(); docs = collections.defaultdict(set)
for l in open('/home/user/mach/ana/orig.jsonl'):
    r = json.loads(l); t = r.get('text', '').replace('\n', ' ')
    for m in OWN.finditer(t):
        s = re.sub(r'\s+', ' ', m.group(1)).strip(' .,-')
        if len(s) < 4 or re.fullmatch(r'[\d .-]+', s): continue
        if s.lower() in ('the', 'this document', 'drawing', 'the author', 'authors', 'all rights reserved'): continue
        orgs[s] += 1; docs[s].add(r['path'])
# role-field persons from the earlier positional scan
pers = collections.Counter()
for l in open('/home/user/mach/ana/fields.jsonl'):
    r = json.loads(l)
    for k, v in r['vals']:
        v = v.strip(':,;')
        if re.fullmatch(r"[A-Z][a-z]+(?:[ .][A-Z][a-z]+){0,2}|[A-Z]\.\s?[A-Z][a-zA-Z]+|[A-Z]{2,}\.[A-Z]{3,}|[A-Z]\.[A-Z]{3,}", v) and len(v) >= 4:
            pers[v] += 1
def zf(t): return max(z(t.lower(), l) for l in ('en', 'de', 'fr', 'es', 'it'))
print('OWNERS'); 
ol = [(len(docs[s]), s) for s in orgs if norm(s) not in known]
ol.sort(reverse=True); print(ol[:120])
print('PERSONS')
pl = [(n, s) for s, n in pers.items() if norm(s) not in known and zf(s.replace('.', ' ').split()[-1]) < 3.5]
pl.sort(reverse=True); print(pl[:100])
json.dump({'own': ol, 'pers': pl}, open('/home/user/mach/p2/h19.json', 'w'), ensure_ascii=False)
