# Untrained 27B against Opus on real hard pages

25 December 2026. Same judge and instructions for both, not told who made the page (`gap/judge.py`). 27B: saved answers of the last round with rules, spec files and code checks (FP8). Opus: first try.

| Pages with a serious error | Untrained 27B | Opus |
|---|---|---|
| The same 12 pages | 10 | 0 |
| All 93 pages of the 27B | 63 (68%; 54% to 80% by document family) | not read |
| 297 other hard pages, judged with the same instructions in the Opus run | not read | 24 (8%; 6% to 12%) |

Only reading errors, without wrong heading rows, missing footers and colors not put into words: 27B 36 of 93 (39%; 26% to 50%), 5 of the same 12. Opus 0 of 12, 20 of 297 (7%).

What is wrong on the 63 pages (`gap/kinds.py`, sorted by the words of the remarks): 35 reading errors, 1 no answer, 18 only the wrong heading row, 4 only a color or mark that isn't put into words, 5 only small parts or a mix of these.
Reading errors are mostly values in the wrong column of wide tables, merged cells, charts and cards turned into wrong tables, and missing sections or footnotes. Wrong words or digits are rare: 1 page for words, 0 for numbers.

Limits: Opus has read only 12 of the 93 pages. The 297 pages are other pages, so that comparison is indirect. The judge is a Claude model. Three of its remarks on the 27B were compared with the PDF by hand: all three pages are wrong, though on one the wrong column was named inexactly.
