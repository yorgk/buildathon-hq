import json, re, os, gzip, collections
from multiprocessing import Pool
rows=[l.split('\t')[0] for l in gzip.open('/home/user/buildathon-hq/kits/machina/manifest.tsv.gz','rt') if not l.startswith('#')]
DATE=re.compile(r'^(19|20)\d\d[-_.]?\d\d[-_.]?\d\d$|^\d\d[-_.]\d\d[-_.](19|20)?\d\d$')
VER=re.compile(r'^[vV]?\d+([._]\d+)+[a-z]?$')
STD=re.compile(r'^(ISO|DIN|EN|GB|ASTM|ANSI|ASME|JIS|IEC|BS|NF|UNE|GOST|AISI|SAE|M\d)',re.I)
def cands(stem):
    out=set()
    for run in re.split(r'[\s,()\[\]{}+&#;]+',stem):
        run=run.strip('-._')
        for c in {run, re.split(r'[_\-. ]rev',run,flags=re.I)[0].strip('-._')}:
            if len(c)<5 or DATE.match(c) or VER.match(c) or STD.match(c): continue
            nd=sum(ch.isdigit() for ch in c); nl=sum(ch.isalpha() for ch in c)
            if (nd>=3 and nl>=1) or (nd>=6 and nl==0 and re.search(r'[-_.]',c)) or (nd>=7 and nl==0):
                out.add(c)
    return out
proj_of={}
cand=collections.defaultdict(set)
for p in rows:
    stem=os.path.basename(p)
    stem=re.sub(r'(\.(prt|asm|drw)\.\d+|\.[A-Za-z0-9]{1,6})$','',stem)
    for c in cands(stem):
        cand[c].add('/'.join(p.split('/')[:3]))
print('candidates',len(cand))
import ahocorasick
A=ahocorasick.Automaton()
for c in cand: A.add_word(c.casefold(),c)
A.make_automaton()
hits=collections.defaultdict(set)
for l in open('/home/user/mach/ana/orig.jsonl'):
    r=json.loads(l)
    t=r.get('text','')+' '+' '.join(map(str,r.get('meta',{}).values()))
    low=t.casefold()
    if len(low)!=len(t): continue
    proj='/'.join(r['path'].split('/')[:3])
    for end,c in A.iter(low):
        st=end-len(c)+1
        b=t[st-1] if st>0 else ' '; a=t[end+1] if end+1<len(t) else ' '
        if not b.isalnum() and not a.isalnum():
            hits[c].add(proj)
keep={c:sorted(v) for c,v in hits.items()}
json.dump({c:{'text_projects':v,'file_projects':sorted(cand[c])} for c,v in keep.items()},open('/home/user/mach/p2/parts_raw.json','w'),indent=0)
print('in pdf text',len(keep))
multi=sorted(((len(v),c) for c,v in keep.items()),reverse=True)[:60]; print(multi)
