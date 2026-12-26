# Sample of 27 pages, December 25, 2026

| Pages | Number | Calls | Result |
|---|---|---|---|
| Read by code, error found by a spec file | 8 | 22 | all passed; the spec file was wrong on 1 |
| English drafts with a table, picked at random | 8 | 24 | all passed after one reading |
| Read by a model earlier, listed with an open error | 11 | 30 | all passed; 6 had been repaired before the sample; the agent ran on 5 |

- 15 of the 27 were compared with the PDF by eye (their tables, not every word): no serious error seen.
- The agent repaired 2 pages, showed twice that the spec file was wrong, and made 1 harmless change that was not needed.
- 76 calls moved the 5-hour window from 26% to 28%. The scale only shows whole percents, so an estimate from it is rough.
- After the sample the spec check was corrected: "main row: sub-row" in one cell is no longer called two labels. It had cost 2 pages an extra reading.
- The sample is too small to say how often a passed page is still wrong.

# The judge's exam, December 25, 2026

15 pages that were compared with the PDF by eye. Each was judged twice as it is, and once with each kind of planted error it allows: 64 planted errors, 94 readings, about 2% of a 5-hour window. See `evaluate.py` and runs/judge-exam.

| Planted error | Number | Found |
|---|---|---|
| Digit changed | 11 | 11 |
| Values swapped between rows | 12 | 12 |
| Row missing | 13 | 13 |
| Value in the wrong column | 3 | 3 |
| Merged cell lost | 5 | 5 |
| Two rows in one | 10 | 10 |
| Small word missing | 6 | 6 |
| Yes and no exchanged | 4 | 4 |

- False alarms: 3 of 30 readings, on 2 of the 15 pages. One is a second heading row, the other a cell that the PDF's lines show as merged but that looks empty.
- The free checks by code find 33 of the 64 (spec files 9, count of words and numbers 26).
- Found by the exam: code dropped right remarks about missing words when the same words stand elsewhere in our text (4 remarks). No planted error got through because of it. Corrected in `blocks.look_up`, with a test.
- Limits: planted errors are cleaner than real ones, only 15 pages, one error a page. Unlike a real error, none came from the reader itself. 64 of 64 fits a true miss rate of up to about 5%.
