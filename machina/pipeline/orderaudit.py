import sys,os,re,random,collections
sys.path.insert(0,'/home/user/buildathon-hq/machina/pipeline')
import pymupdf, pypdf; pymupdf.TOOLS.mupdf_display_errors(False)
from identities import Registry
from pdfproc import process_pdf
r=Registry.load('identities_v4.json')
pdfs=[os.path.join(a,f) for a,_,fs in os.walk('focus') for f in fs if f.lower().endswith('.pdf')]
random.seed(11); random.shuffle(pdfs)
c=collections.Counter()
for p in pdfs[:500]:
    try:
        t0=' '.join(pg.extract_text() or '' for pg in pypdf.PdfReader(p).pages[:3])
        hits=r.find(t0.replace('\n',' '))
        if not hits: continue
        st=process_pdf(p,'/tmp/oa.pdf',r); c['pdfs']+=1; c['inplace_ops']+=st.get('inplace',0); c['redact_hits']+=st['text_hits']
        t1=' '.join(pg.extract_text() or '' for pg in pypdf.PdfReader('/tmp/oa.pdf').pages[:3]).replace('\n',' ')
        for f,i in hits:
            c['ids']+=1
            ps=i['pseudonym']
            k=t1.find(ps)
            if k<0: c['pseudo_missing']+=1; continue
            # is the pseudonym "in place": the original's left context is right before it in pypdf order?
            j=t0.replace('\n',' ').find(f); ctx=t0.replace('\n',' ')[max(0,j-6):j].strip()
            if ctx and ctx in t1[max(0,k-12):k]: c['in_place']+=1
            else: c['elsewhere']+=1
    except Exception as e: c['err']+=1
print(dict(c))
