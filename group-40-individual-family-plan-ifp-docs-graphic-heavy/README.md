# Group 40: individual & family plan (IFP) docs: graphic-heavy

5 PDFs listed in `files.txt` (`files.csv` adds pages, size and complexity score), 25 pages, group 40 of the ranked groups in
`../similar_harness_spec.md` (median complexity score 4.22). The folder was created by `src/make_60_groups/make_group_dirs.py`;
`src/` is a copy of group 30's harness (a single-column text reader), so for other layouts expect order or precision failures that need layout logic. No LLM is used.

```bash
python src/harness_text.py all    # render + check every PDF, writes processing-times.*
python src/qc.py build            # qc-result.json, out/qc-base.json
python src/build_review.py        # src/review.html
python src/serve_review.py        # http://127.0.0.1:8809/src/review.html
```

`out/` and `src/review.html` are generated and not committed. No specs exist yet for this group.
