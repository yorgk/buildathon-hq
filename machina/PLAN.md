# Machina CAD De-ID: pipeline plan

## Corpus profile (from manifest.tsv, 188,722 files, 139.7 GB)

- 708 projects under `sources/{github,gitlab,catalog,web,existing}/<project>/...` plus 4 big archives in `archives/`.
  GitHub folders are named `<owner>__<repo>[__<hash>]`: owner and repo are identities.
- By bytes: STEP/STP 54 GB (62k files), STL 15 GB, `.1` Creo versions 11 GB (`*.prt.1`), SolidWorks 15.6 GB
  (18.8k parts, 2.5k assemblies, 1.6k drawings), PDF 6 GB (10k), zip/tar 7 GB, SAT 4.5 GB, OBJ 4 GB, IGES 4.4 GB,
  FreeCAD 3 GB, 3MF 3 GB, Inventor 2.6 GB, SVG 1.5 GB, Fusion f3d 1.5 GB, DXF/DWG, Parasolid, Solid Edge, images.
- 35k groups of identical files (76k files): process each unique content once.
- 24 empty files; some invalid files (document them in README.txt).
- Largest file 1.42 GB (both under the scorer's 2 GB cap).

## What identifiers look like (from a 1.3k-file stratified sample)

- STEP `FILE_NAME`: author `('Rene Poeschl','poeschlr@gmail.com')`, `('EDY')`; file names with project/product
  names (`reBot_B601_...`) and internal part numbers (`332000196`); GBK-encoded Chinese text.
- Emails in text and binary: `DanL@drexel.edu`, `regli@cme.nist.gov`, `richard.dickerson@sdrc.com`, ...
- Domains/URLs: `repos.mcs.drexel.edu`, `gicl.mcs.drexel.edu`, `www.trapezium.com`, `www.step.parts`, `github.com/...`.
  **Do not touch format-required URIs** (`www.w3.org`, `ns.adobe.com`, `purl.org`, `inkscape.org`/`sodipodi` namespaces).
- OLE property sets: Inventor `author: U.Rapp`; SolidWorks `last_saved_by: Guille`.
- Container check: Inventor `.ipt/.iam/.idw` are OLE. Most SolidWorks files are the **2015+ non-OLE section
  archive**; only a few are OLE.

## Pipeline

1. **Inventory pass (cheap, full corpus, streaming):** for every file, extract candidate identifiers by type:
   path segments; STEP/IGES/DXF/SAT/OBJ/SVG/3MF/FCStd headers and text; PDF metadata, XMP, text, attachments;
   OLE property sets (Inventor, old SolidWorks); section-archive properties (new SolidWorks via sldfile);
   STL headers; emails, URLs, phone numbers, addresses by regex; archive member names. Store counts + where seen.
2. **Classify** candidates into identities (person, company, project, part number, email, domain, account) vs
   engineering vocabulary to keep (materials, standards like ISO 8752, units, generic part words). Rules first,
   then an LLM pass over the *unique candidate list* (tens of thousands of strings, not the files), reviewed.
3. **Mapping:** one global table original → pseudonym, per type, deterministic (keyed hash → word lists), so
   `Rene Poeschl` → `Person 0412`-style meaningful names, emails → `user0412@example.com`, domains →
   `org0412.example`, part numbers → same-shape digits. Case and spacing variants map together. Same-length
   variants for binary contexts.
4. **Apply per format:** text formats: token-aware replacement; PDF: PyMuPDF redact + reinsert + scrub;
   OLE: rewrite property streams same-length; new SolidWorks: sldfile property edits + same-length string
   replacement in decompressed sections; STL header: rewrite 80 bytes; archives: recurse and repack;
   images/previews: replace or blank embedded thumbnails that show identifiers.
5. **Rename** files and folders through the mapping and rewrite every reference (assembly → part paths,
   STEP external refs, drawing → model links) in the same pass.
6. **Verify:** re-scan output for every original identifier (bytes, UTF-16, GBK); open-check each format
   (parse STEP, open PDF, olefile, zip test) to prove usability; diff geometry-bearing bytes untouched.
7. **Upload:** stream in batches (60 GB local disk): download → process → upload → delete.

## Attempt strategy (20 attempts, 2/hour, ≥ 20 min grading)

- Attempt 1 early: paths + text formats + emails/domains, everything else copied. Reads the category breakdown.
- Each later attempt fixes the weakest category. Log every category count in `LOG.md`.
- Last attempt must start uploading by ~7 AM Sunday.

## Scoring categories (from attempt-1 feedback, Fri 7:38 PM): 1,000 checks

| Category | Checks | Probe (2.2k-file subset) |
|---|---|---|
| Scoped PDF identifier removal | 300 | 0 |
| Same-identity consistency across PDFs | 200 | 0 |
| Drawing/model correspondence | 200 | 3 |
| Identity non-collision triplets | 100 | 0 |
| OLE saved-account pseudonymization | 25 | 0 |
| OLE cross-stream identity residue | 25 | 0 |
| OLE preview consistency | 25 | 0 |
| OLE container integrity | 25 | 0 |
| Original identifier leakage | 20 | 0 |
| Relationships and references | 20 | 0 |
| Pseudonym consistency | 15 | 0 (1 not checked) |
| Engineering information preservation | 15 | 0 |
| Distinct identities stay distinct | 10 | 0 |
| Native OLE streams and hidden surfaces | 10 | 0 |
| Packaging, scope and repeatability | 10 | 1 (1 not checked) |

**Implications.** PDFs + identity mapping = 600. Drawing/model correspondence = 200 and mostly passes when
files are left as they are (likely the bulk of the 292 baseline): never break a drawing↔model pairing.
OLE = 100. New-format SolidWorks, STEP, STL have no dedicated category. Order: PDFs → OLE → paths/text.
