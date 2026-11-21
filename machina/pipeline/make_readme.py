"""Write attempt-N/README.txt and attempt-N/code/ from a finished run.

    python make_readme.py WORK ATTEMPT_DIR N

README lists run instructions, what is covered, limitations, and every source defect or omission by its
FINAL (de-identified) path, as the brief asks. No raw identifiers, no mapping, no logs.
"""
import collections, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    work, out_dir, n = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out_dir, exist_ok=True)
    rows = [json.loads(l) for l in open(os.path.join(work, "files.jsonl"), encoding="utf-8")]
    kinds = collections.Counter(r["kind"] for r in rows)
    defects = [r for r in rows if r["kind"] in ("empty", "fallback-bytes", "fallback-copy", "copy-huge", "missing-input")]
    code = os.path.join(out_dir, "code")
    shutil.rmtree(code, ignore_errors=True)
    shutil.copytree(HERE, code, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "identities*.json", "*.jsonl"))
    lines = [
        f"Machina CAD De-ID - attempt {n}",
        "",
        "HOW TO RUN",
        "  python3 -m pip install -r code/requirements.txt",
        "  python3 code/discover.py manifest.tsv INPUT_DIR candidates.json      # candidate identities",
        "  python3 code/build_identities.py candidates.json INPUT_DIR identities.json   # private mapping input",
        "  python3 code/run_attempt.py --manifest manifest.tsv --identities identities.json --work WORK \\",
        "      --dest gs://<bucket>/<team>/attempt-N/ --cache INPUT_DIR",
        "  identities.json (original -> pseudonym) is private and is not part of this submission.",
        "",
        "WHAT IS DONE",
        "  * One global identity registry (people, accounts, hosts, organisations, emails, domains); each identity",
        "    gets one deterministic pseudonym used everywhere; distinct identities never share a pseudonym.",
        "  * PDFs: visible text redacted and rewritten in place with the pseudonym (vector graphics and images are",
        "    untouched), metadata, XMP, outlines, annotations and embedded-file names.",
        "  * OLE files (Inventor, Solid Edge, legacy SolidWorks, Office): saved-account properties (Author, Last",
        "    saved by, Manager, Company, Inventor design-tracking account) and every stream rewritten in place with",
        "    same-length pseudonyms, so container structure and offsets are unchanged.",
        "  * Archives (zip/3mf/FCStd/tar): members processed recursively and repacked; member names mapped.",
        "  * Text CAD formats (STEP, IGES, DXF, SAT, OBJ, SVG, ...) and other text: identity replacement.",
        "  * Other binaries: same-length in-place replacement of identity strings (ASCII and UTF-16).",
        "  * File and folder names: identity tokens mapped; extensions and non-identifying path parts kept.",
        "",
        "LIMITATIONS",
        "  * SolidWorks 2015+ native files use a proprietary compressed container; only uncompressed strings are",
        "    rewritten in them. Raster images and embedded previews are not OCR'd or redrawn.",
        "  * Identity discovery is rule-based (paths, metadata, accounts, emails, domains, legal-entity names);",
        "    identifiers that appear only as free text in uncommon forms may remain.",
        "",
        f"FILE COUNTS BY HANDLING: {dict(kinds)}",
        "",
        "SOURCE DEFECTS AND OMISSIONS (final paths)",
    ]
    for r in defects:
        why = {"empty": "empty source file (kept as empty)",
               "fallback-bytes": "could not be parsed (e.g. password-protected/AES zip or malformed file); "
                                 "byte-level identity replacement applied instead",
               "fallback-copy": "could not be parsed or rewritten; copied unchanged",
               "copy-huge": "larger than 2 GB; copied unchanged",
               "missing-input": "not available from the input source"}[r["kind"]]
        lines.append(f"  corpus/{r.get('out') or r['path']}: {why}")
    open(os.path.join(out_dir, "README.txt"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"README with {len(defects)} defects; code copied")


if __name__ == "__main__":
    main()
