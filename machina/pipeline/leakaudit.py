import sys,os,re,random,json,collections
sys.path.insert(0,'/home/user/buildathon-hq/machina/pipeline')
import pymupdf; pymupdf.TOOLS.mupdf_display_errors(False)
from identities import Registry, norm
from pdfproc import process_pdf
r=Registry.load('identities_v4.json')
# loose keys: alnum-only lowercase, len>=5, for global identities
loose={}
for i in r.items:
    if i['scope']!='global': continue
    for v in i['variants']:
        k=re.sub(r'[^0-9a-z]','',v.casefold())
        if len(k)>=5: loose.setdefault(k,i)
def surfaces(path):
    d=pymupdf.open(path); out=[]
    for i,p in enumerate(d):
        if i>=4: break
        out.append(('text',p.get_text()))
        out+= [('link',l.get('uri','')) for l in p.get_links()]
    out+= [('meta',' '.join(str(v) for v in (d.metadata or {}).values()))]
    out+= [('xmp',d.get_xml_metadata() or '')]
    out+= [('toc',' '.join(t[1] for t in d.get_toc()))]
    d.close(); return out
pdfs=[os.path.join(a,f) for a,_,fs in os.walk('focus') for f in fs if f.lower().endswith('.pdf')]
random.seed(11); random.shuffle(pdfs)
stats=collections.Counter(); leaks=collections.Counter(); ex={}
for p in pdfs[:900]:
    try:
        before=' '.join(t for _,t in surfaces(p))
        bl=re.sub(r'[^0-9a-z]','',before.casefold())
        present={k for k in loose if k in bl}
        if not present: continue
        stats['pdfs_with_ids']+=1
        process_pdf(p,'/tmp/la_out.pdf',r)
        for kind,t in surfaces('/tmp/la_out.pdf'):
            tl=re.sub(r'[^0-9a-z]','',t.casefold())
            for k in present:
                if k in tl:
                    leaks[(kind,loose[k]['type'])]+=1; ex.setdefault((kind,loose[k]['type']),[]).append(loose[k]['canonical'])
                    stats['leak_hits']+=1
    except Exception as e:
        stats['err']+=1
print(dict(stats))
for k,n in leaks.most_common(15): print(n,k,collections.Counter(ex[k]).most_common(6))
