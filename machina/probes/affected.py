import json, sys
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from identities import Registry
a = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt4.json'); a.compiled()
b = Registry.load(sys.argv[1]); b.compiled()
rows = {l.split('\t')[0]: l for l in open('/home/user/mach/pdfs.tsv') if not l.startswith('#')}
out = open(sys.argv[2], 'w'); out.write('# path\tbytes\tmd5\turl\n'); n = 0
for l in open('/home/user/mach/ana/orig.jsonl'):
    r = json.loads(l)
    t = r.get('text', '') + '\n' + '\n'.join(map(str, r.get('meta', {}).values()))
    fa = sorted((s, i['pseudonym']) for s, i in a.find(t)); fb = sorted((s, i['pseudonym']) for s, i in b.find(t))
    if fa != fb or 'text' not in r:
        out.write(rows[r['path']]); n += 1
print('affected', n)
