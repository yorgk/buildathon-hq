import sys, json, re, os, collections
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry
reg = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt9_pdf.json'); reg.compiled()
def mp(rel):
    parts = rel.split('/')
    out = []
    for i, seg in enumerate(parts):
        if i == len(parts) - 1:
            stem, ext = os.path.splitext(seg)
            out.append(reg.replace_text(stem) + ext)
        else:
            out.append(reg.replace_text(seg))
    return '/'.join(out)
pairs = []; ch = 0; seen = collections.Counter()
for l in open('/home/user/mach/pdfs.tsv'):
    if l.startswith('#'): continue
    rel = l.split('\t')[0]; new = mp(rel)
    if new != rel: ch += 1
    seen[new] += 1
    pairs.append((rel, new))
print('pdfs', len(pairs), 'renamed', ch, 'collisions', sum(1 for v in seen.values() if v > 1))
json.dump(pairs, open('/home/user/mach/p2/rename_pairs.json', 'w'))
for a, b in pairs[:0]: pass
import random; random.seed(1)
for a, b in random.sample([p for p in pairs if p[0] != p[1]], 8): print(a[-70:], '\n  ->', b[-70:])
