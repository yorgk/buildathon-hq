import json, sys, os, shutil
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
from multiprocessing import Pool
REG = None
def init():
    global REG
    from identities import Registry
    REG = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt9_pdf.json'); REG.compiled()
def one(rel):
    src = os.path.join('/home/user/mach/p3out/corpus', rel); dst = os.path.join('/home/user/mach/p4work', rel)
    os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst)
    try:
        from pdfocr import ocr_redact
        return rel, ocr_redact(dst, REG), None
    except Exception as e:
        shutil.copyfile(src, dst); return rel, 0, repr(e)[:80]
if __name__ == '__main__':
    rs = [json.loads(l) for l in open('/home/user/mach/ana/orig.jsonl')]
    tl = [r['path'] for r in rs if 'err' not in r and len(r.get('text', '').strip()) < 30 and r.get('pages', 0) >= 1]
    with Pool(4, initializer=init) as p, open('/home/user/mach/p4work.jsonl', 'w') as o:
        for rel, h, e in p.imap_unordered(one, tl, chunksize=2):
            o.write(json.dumps({'path': rel, 'hits': h, 'err': e}) + '\n'); o.flush()
