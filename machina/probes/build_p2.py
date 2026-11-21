import json, re, sys
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry
reg = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt4.json')
n0 = len(reg.items)
DROP = set(sys.argv[2].split('|')) if len(sys.argv) > 2 else set()
if DROP:
    from identities import norm
    reg.items = [i for i in reg.items if i['canonical'] not in DROP]
    reg.by_key = {k: i for k, i in reg.by_key.items() if i['canonical'] not in DROP}
    print('dropped', n0 - len(reg.items)); n0 = len(reg.items)
cur = json.load(open('/home/user/mach/p2/curated.json'))
for typ, names in cur.items():
    for nm in names:
        vs = {nm, nm.replace('-', ' '), nm.replace(' ', '-'), nm.replace(' ', '_'), nm.replace(' ', ''), nm.upper()}
        reg.add(typ, nm, sorted(vs), 'global')
n1 = len(reg.items)
parts = json.load(open('/home/user/mach/p2/parts.json'))
skip = re.compile(r'^(CR\d{4}|\d{4,5}[A-Z]\d{2,4}|Body\d+|\d+B\d+)$')
np_ = 0
for c in sorted(parts):
    if skip.match(c): continue
    reg.add('part', c, [c], 'global'); np_ += 1
reg.save(sys.argv[1])
print('base', n0, 'curated', n1 - n0, 'parts', np_, 'total', len(reg.items))
