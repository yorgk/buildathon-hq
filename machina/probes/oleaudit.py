import sys, os, zlib, json, collections
sys.path.insert(0, '/home/user/buildathon-hq/machina/pipeline')
import olefile
from identities import Registry
from oleproc import process_ole, _variants, account_values, ACCOUNT_PIDS
reg = Registry.load('/home/user/buildathon-hq/machina/private/identities_attempt9.json'); reg.compiled(); pats = _variants(reg)
def accounts(path):
    o = olefile.OleFileIO(path); acc = {}
    for e in o.listdir(streams=True, storages=False):
        n = e[-1]
        if n.startswith('\x05'):
            try: vals = account_values(o.openstream(e).read())
            except Exception: continue
            for pid, v in vals.items():
                t = v[2].strip()
                if t and pid not in (0, 1): acc[(n, pid)] = t
    o.close(); return acc
def blobs(path):
    o = olefile.OleFileIO(path)
    for e in o.listdir(streams=True, storages=False):
        try: d = o.openstream(e).read()
        except Exception: continue
        yield '/'.join(e), d
        # zlib anywhere (old SW 'Contents' etc.)
        for k in range(min(len(d), 4096)):
            if d[k] == 0x78 and k + 1 < len(d) and d[k + 1] in (0x01, 0x5e, 0x9c, 0xda):
                try:
                    yield '/'.join(e) + '#z', zlib.decompressobj().decompress(d[k:k + 50_000_000]); break
                except Exception: pass
    o.close()
res = collections.Counter(); ex = collections.defaultdict(list)
for dp, _, fs in os.walk('ole/in'):
    for f in fs:
        p = os.path.join(dp, f)
        if open(p, 'rb').read(8) != b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1': continue
        acc = accounts(p)
        out = '/tmp/oleaudit_out'
        try: st=process_ole(p, out, reg, pats); res['zlib_hits']+=st.get('zlib_hits',0)
        except Exception as e: res['crash'] += 1; continue
        acc2 = accounts(out)
        o2=olefile.OleFileIO(out); [o2.openstream(e).read() for e in o2.listdir()]; o2.close()
        ext = f.rsplit('.', 1)[-1].lower()
        # which props: names of streams
        accts = {t for (n, pid), t in acc.items() if pid in ACCOUNT_PIDS.get(n, {})}
        for (n, pid), t in acc.items():
            if pid in ACCOUNT_PIDS.get(n, {}):
                t2 = acc2.get((n, pid), '')
                res[(ext, 'acct_field', 'changed' if t2 and t2 != t else ('blank' if not t2 else 'SAME'))] += 1
                if t2 == t: ex['same'].append((ext, n[1:8], pid, t))
        # residue: any account string (len>=3) in any stream incl. zlib
        if accts:
            left = set()
            for name, d in blobs(out):
                low = d.lower()
                for t in accts:
                    if len(t) < 4: continue
                    for enc in ('latin-1', 'utf-16-le'):
                        try: b = t.lower().encode(enc)
                        except UnicodeEncodeError: continue
                        if b in low: left.add((t, name.split('/')[-1][:30], enc))
            res[(ext, 'files_with_accts')] += 1
            if left: res[(ext, "files_residue")] += 1; ex["res"].append((ext, sorted(left)[:4]))
print(sorted(((str(k),v) for k,v in res.items())))
for k in ex: print(k, ex[k][:25])
