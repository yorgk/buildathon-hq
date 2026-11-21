"""Assemble a PDF-only probe folder: corpus/<ORIGINAL path> (no renaming) from one or more work dirs
(later work dirs override earlier ones), plus code/ and README.txt."""
import json, os, sys, shutil, subprocess
dst = sys.argv[1]; works = sys.argv[3:]; label = sys.argv[2]
src_of = {}
for w in works:
    for l in open(os.path.join(w, 'files.jsonl')):
        r = json.loads(l)
        p = os.path.join(w, 'out/corpus', r['out'])
        if os.path.exists(p):
            src_of[r['path']] = p
shutil.rmtree(dst, ignore_errors=True)
for rel, p in src_of.items():
    o = os.path.join(dst, 'corpus', rel)
    os.makedirs(os.path.dirname(o), exist_ok=True)
    os.link(p, o)
code = os.path.abspath(os.path.join(dst, 'code')); os.makedirs(code)
subprocess.run(f"cd /home/user/buildathon-hq && git archive HEAD machina/pipeline | tar -x -C {code} --strip-components=2", shell=True, check=True)
shutil.copy('/home/user/buildathon-hq/machina/pipeline/identities.py', code)   # working-tree version used
for f in ('assemble.py', 'build_p2.py', 'candidates_parts.py', 'affected.py'):
    if os.path.exists('/home/user/mach/p2/' + f): shutil.copy('/home/user/mach/p2/' + f, code)
open(os.path.join(dst, 'README.txt'), 'w').write(f"""Machina CAD De-ID - {label}

This attempt is a diagnostic probe: corpus/ holds only the PDF files of the input, de-identified with the
pipeline in code/ (run_attempt.py -> pdfproc.py/pdfinplace.py), at their original relative paths
(no path renaming in this probe). Non-PDF files are intentionally omitted from this probe.

HOW TO RUN
  python3 -m pip install -r code/requirements.txt
  python3 code/run_attempt.py --manifest pdfs.tsv --identities identities.json --work WORK --dest DEST --no-upload
  python3 code/assemble.py OUT "{label}" WORK
  identities.json (original -> pseudonym) is private and not part of this submission.

LIMITATIONS
  PDFs without a text layer (scans, vector-lettered drawings) are not OCR'd in this probe.
""")
print(len(src_of), 'files assembled')
