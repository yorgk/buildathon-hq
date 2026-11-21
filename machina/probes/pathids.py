import json, re, sys, collections
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry, norm
from wordfreq import zipf_frequency as z
reg = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt9_pdf.json')
def zf(t): return max(z(t.lower(), l) for l in ('en', 'de', 'fr', 'es', 'it', 'nl', 'pt'))
GEN = set('pdf pdfs drawing drawings dwg dwgs cad step stl parts part assembly assemblies docs documentation files file extracted export exports model models hardware mechanical design designs src source sources github gitlab web catalog existing main master release rev print prints plans plan sheet sheets images img data project projects resources library lib v1 v2 v3 old new final version archive tools tool'.split())
cand = collections.Counter(); where = collections.defaultdict(set); ex = {}
for l in open(sys.argv[1] if len(sys.argv)>1 else '/home/user/mach/ana/orig.jsonl'):
    r = json.loads(l); t = r.get('text', '')
    if len(t) < 30: continue
    tl = norm(t)
    segs = r['path'].split('/')[2:]
    segs[-1] = re.sub(r'\.[A-Za-z0-9]+$', '', segs[-1])
    phrases = set()
    for s in segs:
        for part in re.split(r'__|/', s):
            part = part.strip(' -_.')
            if not part or re.fullmatch(r'[0-9a-f]{12}', part): continue
            phrases.add(part)
            for tok in re.split(r'[\s_\-.,()]+', part):
                if len(tok) >= 4 and not tok.isdigit() and tok.lower() not in GEN and zf(tok) < 3.0:
                    phrases.add(tok)
    for p in phrases:
        k = norm(p)
        if len(k) < 4 or k in GEN or reg.by_key.get(k): continue
        if re.search(r'(?<![a-z0-9])' + re.escape(k) + r'(?![a-z0-9])', tl):
            cand[p] += 1; where[p].add('/'.join(r['path'].split('/')[:3]))
out = {p: n for p, n in cand.items() if not (' ' in norm(p) and zf(p.split()[0]) >= 3 and all(zf(w) >= 3 for w in re.split(r'[\s_\-.]+', p) if w))}
json.dump(out, open('/home/user/mach/p2/pathids_out.json', 'w'), ensure_ascii=False, indent=0)
print(len(cand), len(out), 'pdf-hits', sum(out.values()))
print(sorted(out.items(), key=lambda x: -x[1])[:150])
