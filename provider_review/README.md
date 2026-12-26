# Review site for the provider directories

Start it, then open http://127.0.0.1:8531

```bash
/Users/dc/united/bin/py /Users/dc/united/provider_review/server.py
```

- **Input:** reads `providers/out` and the PDFs, and never writes there. New results are picked up within about 20 seconds of a document being finished. The newest full read of a document replaces its sample.
- **Your answers:** `reviews/reviews.jsonl`. One line for every change, nothing is overwritten, the last line for a page counts.
- **Pages read again:** every answer carries a mark of what was on screen (`seen`; for the first answers it is in `reviews/marks.jsonl`). If the code reads a page again with another result, the answer stays in the file but is no longer counted, and the site asks again.
- **Test pages:** the 60 pages in `providers/score/first60.json`, drawn by the provider work. No hints from the checks are shown on them until all 60 are answered. They and the other test pages in `sets.json` are left out of the riskiest pages and the random check. In an answer, a mark with `"entry": "page"` is about the page as a whole; `missing` counts missed providers.
- **Boxes:** the lines that the reader gave to an entry, worked out again from the PDF when a page is opened. If the reader code changes after a run, boxes and "not captured" can differ from that run until it is repeated.
- **Checks:** the same as in `providers/steps.py`. The check of names across documents is added when a run has finished its check and merge steps. "Looks strange" (very short or long name, long address, odd city) is an extra hint of this site only.
- **Random check:** 50 random pages for each of the 3, 4 and 5 column layouts, 25 for the others, chosen once from all their pages. Tables with lines are only read as a sample, so there the pages come from what was read. The range shown is a 95% interval.
- **Index:** `data/index.db` can be deleted at any time; it is made again at the next start.
- **Change the site:** edit `ui/src`, then `npm run build` in `ui`.

Files: `server.py` the server, `index.py` loads results (slow priority, in the background), `pdfwork.py` page pictures and boxes, `ui/` the React site.
No model and no paid service. Only this Mac can open the site.
