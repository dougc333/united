# Settings for the Opus run on the English hard pages

`english_run.json` has both prompts word for word, the models and the settings. The code that uses them is `../claude_fix.py` (`SYSTEM_TABLES`, `finish`, `place`, `breaks`, `code_check`) and `../judge.py` (`SYSTEM_TABLES`, `one(..., look=True)`, `look_up`). `claude_fix.py hard --final` and then `claude_fix.py hard --final --again` did exactly this run on 72 pages.

**Recommendation:** Opus 5.6 reads, Sonnet 5.6 checks with the stricter table rules, and one correction where a serious error is found.

1. **Read:** Opus gets three pictures of the page, the words stored in the PDF and the first draft. It returns blocks with boxes in pixels of the first picture.
2. **Page writer:** a line break inside a table cell must become `<br>` (`breaks()`). Without it the lines of a cell run together.
3. **Check:** Sonnet, in a new conversation, with the pictures and the HTML. Code throws out remarks whose quotes are wrong (`look_up`). Every `table_cells` remark counts as serious, whatever the judge says.
4. **Code check:** compare words and numbers with the PDF's own text. A difference with a digit in it also asks for a correction.
5. **Correct once:** Opus gets the remarks and may reject wrong ones. Then a new check. A page that still has a serious error goes to a person.

## Measured

| | Sonnet 5.6 | Opus 5.6 |
|---|---|---|
| First instructions: planted table mistakes caught, English and Spanish | 55 of 60 | 53 of 60 |
| Stricter instructions: new planted mistakes caught, English | 60 of 60 | 59 of 60 |
| Untouched pages with a serious remark, stricter instructions | 2 of 30, both correct remarks | the same 2 |
| Real Opus errors on tables turned into text (2 test pages, 3 tries each), first instructions | noticed 6 of 6, rated serious 1 | noticed 0 of 6 |

| 72 English hard pages, stricter check | Pages with a serious error |
|---|---|
| Old reading instructions, first try | 9 (12.5%) |
| Old reading instructions, after one correction | 0 |
| New reading instructions, first try | 0 |

## Limits
- The new reading instructions were written after seeing the 9 failed pages and tested on the same 72 pages. The first 100 new pages are the real test.
- 0 of 72 still allows a true rate of up to about 5%.
- 8 of the 9 failures were a title or note marked as the heading row of a table. The first check had rated that as small.
- The stricter check no longer counts a list with values kept as a two-column table as an error. The first check had called one page seriously wrong for that.
- For indented table rows the reader puts the name of the main row and a colon in front, because the table format can't show indentation. Those words are printed on the page, but not in that cell, so the code check can report them as extra.
- Hidden text in a PDF, such as descriptions for screen readers, can show up as missing words in the code check.
- Allowance: about 0.08% of a 5-hour window a page on the $100 plan for reading, checking and correcting. Checking alone is about 0.02% to 0.03% with Sonnet and about 0.03% with Opus. The meter shows whole percents only.
