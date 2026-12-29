# Review the pages corrected on Colab

Start it, then open http://localhost:8521

```bash
python3 /Users/dc/united/colab_ui/server.py
```

Load the results of the full run (or a newer test file); reviews already made are kept:

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/colab_ui/load.py full ~/Downloads/results_full.tar.gz
```

Reload the page in the browser and choose the set at the top left.

- **Before Colab**: what our own code made from the PDF, before the model saw it. It is made again on the Mac with the code that was sent to Colab.
- **After Colab**: what came back. **Nous**: the earlier result for the same page (test pages only).
- **Claude**: the same page converted by a Claude model, for the pages in the comparison (list: "Colab next to Claude"). The best result is shown; with more than one model you can switch above the page.
- Before is marked where After differs, After where Before differs, Nous where After differs.
- **Red**: a word or number that the PDF's own text does not have. Look at these first; on a scan nothing can be marked this way.
- Point at any text or table to see where it is on the PDF page.
- **Errors on this page** (right side): what Claude found when it read the page. Say "Yes, an error" or "Not an error" for each, or add one it missed. Small errors are hidden and don't count.
- The serious errors with their answers are in `reviews/<set>-errors.json`, without the pages that were left out.
- Status of a page: Not read yet, Ready to verify, No serious errors, Verified (every serious error answered), Left out (your choice), Could not be read.
- **Leave out** records that a page or a whole document should not go in the repository. The list is `reviews/leave_out.json`; no PDF is touched. A reason, "not worth the cost", is optional. A note that says only "remove page" or "remove document" does the same.
- Keys: left and right arrows for pages, up and down for marks, Y right, N wrong, H for the differences, L for the list.
- Your answers and notes are saved in `reviews/<set>.json`, Claude's marks in `judge/<set>.json`.

Have Claude read a set (uses your Claude plan, never an API key; it stops at 80% of the 5-hour allowance and carries on when run again):

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/colab_ui/judge.py test
```

Have Claude convert the pages with serious errors and 20 random pages where Colab did well (also on the plan; `--model haiku` or `sonnet` for another model, `--again` to correct what the judge found):

```bash
/Users/dc/geha/.venv/bin/python /Users/dc/united/colab_ui/claude_fix.py test
```

Results are in `claude/<set>/` (Opus) and `claude/<set>-<model>/`. `build_demo.py` makes `demo/opus-vs-colab.html` from the Opus results.

**What did Opus fix?** http://localhost:8521/opus shows every marked Colab error with the PDF, Colab and Opus next to each other. `bench.py test` makes the comparison by code; `--ask` also asks the judge about the rest. Your answers are in `reviews/opus-test.json`.

The profile on hard and typical pages: `sample.py` draws the pages, `profile.sh` runs everything within 80% of the plan's allowance and carries on when run again.

**Boxes and schema:** http://localhost:8521/boxes draws the boxes of Opus, the Colab model and Docling over the page, with each reader's blocks beside it. `docling_run.py test` makes Docling's reading, `records.py test` writes one shared record a page (`records/test/pages/`) and the scores (`records/test/index.json`). Neither uses a model on the plan. Run `records.py` again after new Opus pages.

`disagree.py test` compares pages where the readers' boxes, order or tables differ with pages where they agree: how often Colab's version has errors there.

**Table exam:** `table_exam.py 2 --look` plants 60 table mistakes and counts how many the check finds. The tested prompts and settings for the English run are in `final/`.

**PDF, Colab and Opus side by side:** http://localhost:8521/proof shows Colab's errors in red (serious) and green (small), and under Opus's version why it passes. `build_proof.py` makes it, and saves every Opus page as `opus_html/<set>/opus_<document>_page-NNN.html`. `opus_html/record.json` says which model made each file, and "not recorded" where that wasn't written down at the time. `strict_check.py` and `strict_check.py --others` run the stricter check on Opus's versions.
