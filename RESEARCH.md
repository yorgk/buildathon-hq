# Research: what has worked before

## RWX: regression test selection (RTS)

- **Dynamic file-level RTS is safe; line-level is not.** Ekstazi tracks the files each test touches and is safe by
  construction ([Gligoric et al. 2015](https://users.ece.utexas.edu/~gligoric/papers/GligoricETAL15Ekstazi.pdf)).
  A Python study found line-level selection missed 16-24% of faults versus 0-2% at file level
  (Kauhanen et al. 2021, via [this search](https://par.nsf.gov/servlets/purl/10421200)). Lesson: line coverage alone
  is too fine for Python; import-time code, class bodies, registries and data files escape it.
- **Refine to cut waste:** FineEkstazi ignores changes that cannot change behaviour and selects up to ~80% fewer
  tests with no new misses ([Liu et al. ISSTA 2023](https://www.cs.cornell.edu/~legunsen/pubs/LiuETAL23FineRTS.pdf)).
- **Static RTS** (STARTS) is cheaper but misses through reflection/dynamic dispatch
  ([STARTS](https://www.researchgate.net/publication/321260915_STARTS_STAtic_regression_test_selection),
  [comparison](https://www.sciencedirect.com/science/article/abs/pii/S0164121221002582)).
- **ML selection** (Meta) halves cost but catches only ~99.9% of bad changes
  ([Meta 2018](https://engineering.fb.com/2018/11/21/developer-tools/predictive-test-selection/)). With 300 s per miss,
  ML can only rank, never cut alone.
- **Tooling:** coverage.py dynamic contexts (`--cov-context=test`) record which test ran each line; code run before a
  test starts lands in the empty context, i.e. import-time lines are unattributed
  ([docs](https://coverage.readthedocs.io/en/6.5.0/contexts.html)). pytest-testmon does method-level fingerprints
  ([PyPI](https://pypi.org/project/pytest-testmon)).

**Our design:** layered. (1) changed function/method bodies → tests from per-test line coverage; (2) changed
module-level or class-body lines (token maps, dialect tables, `FUNCTIONS` dicts) → wider net: tests that *use* the
changed name (trace attribute reads), else tests that import that module; (3) fixture/data files → tests that opened
them (trace `open`); (4) test-file edits → the edited tests; (5) comment/whitespace-only → nothing, after checking with
`ast` that the parsed tree is unchanged (comments are "not promised harmless": verify, e.g. `# noqa`, docstrings,
encoding lines); (6) bin-pack across workers. Measure on synthetic mutants labeled by actually running the suite.

## Machina: de-identifying an engineering corpus

- **PDF:** PyMuPDF redaction + re-insert text with the span's font/size
  ([#2808](https://github.com/pymupdf/PyMuPDF/discussions/2808), [#1674](https://github.com/pymupdf/PyMuPDF/discussions/1674));
  `doc.scrub()` and `embfile_del()` for metadata, XMP, attachments
  ([guide](https://www.document-data-automation.com/automating-pdf-extraction-generation/redacting-sensitive-data-in-pdfs/)).
  Re-extract text afterwards and assert no identifier remains.
- **STEP (ISO 10303-21):** author and organization sit in `FILE_NAME` in the plain-text header; all fields except
  time_stamp and schema may be empty strings ([Wikipedia](https://en.wikipedia.org/wiki/ISO_10303-21)). Product names
  and part numbers also appear in `PRODUCT(...)` entities in the body.
- **STL:** 80-byte binary header often carries the exporter or author ([STL](https://www.wikipedia.com/wiki/STL_format)).
- **SolidWorks:** pre-2015 files are OLE; 2015+ use a proprietary "section archive". [sldfile](https://github.com/weianweigan/sldfile)
  (.NET) reads and edits document and configuration custom properties in both containers and preserves untouched
  streams byte-for-byte. [OpenSW](https://github.com/cehaho/OpenSW) reads them in Python. Drawings keep zlib streams
  such as `Contents/DisplayLists__ZLB` ([cadshift](https://cadshift.com/blog/slddrw-file-format-solidworks-drawing-extension/)).
- **Inventor:** OLE containers; [InventorLoader](https://github.com/jmplonka/InventorLoader/blob/master/README.md) reads them
  with olefile. iProperties live in OLE property-set streams (standard summary info plus Inventor-specific sets).
- **Binary safety trick:** same-length replacement (pseudonym padded to the original byte length, in both UTF-8 and
  UTF-16LE) keeps every offset valid; compressed streams need inflate → replace → deflate with lengths fixed up.
- **Entity detection:** Presidio supports deny-list recognizers and custom operators
  ([tutorial](https://microsoft.github.io/presidio/tutorial)), but the core here is a corpus-wide dictionary, not NER.

## Databricks (reference only)

- 1BRC lessons: SIMD delimiter scan, integer parsing, chunk per thread, merge at end
  ([BarrCodes](https://barrcodes.dev/posts/1brc/), [Rust 1.89 s](https://autognosi.medium.com/1-billion-row-challenge-in-rust-in-1-89-s-zero-unsafe-in-the-hot-loop-e14cbf0dcbcc)).
  DuckDB beat Polars and local Spark on one 8-core box ([engine-bench](https://github.com/firfircelik/engine-bench)).
  Union-find for linked IDs ([graph components in DuckDB](https://maxhalford.github.io/blog/graph-components-duckdb)).

## Mech Royale (reference only)

- Zone killed a third of LLM players in a 30-game battle royale study; pure safety never won
  ([OpenRouter](https://openrouter.ai/blog/insights/royale-last-agent-standing/)). Melee bots favour anti-gravity
  movement and dodging at predicted impact points ([RoboWiki](https://www.cse.chalmers.se/~bergert/robowiki-mirror/RoboWiki/robowiki.net/wiki/MeleeStrategy.html)).
