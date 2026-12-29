# Tables and figures

**Table:** the meaning is in the row and column where a value sits. Extract rows that keep their headings, group labels and footnotes.
**Figure:** the meaning is in marks: length, position, color, arrows, very large numbers. Extract the title, a data table when the values are printed, and a short description. Mark values that had to be read off an axis as estimates.
**Text:** paragraphs, lists and forms. **Picture:** a photo or drawing leads the page and holds no data.

| In between | Counts as | Why |
|---|---|---|
| Shaded table, heat map (EY p. 10, ICER p. 45) | table | every value is printed in a cell; the color only repeats it |
| Bars inside a grid (HCCI p. 18) | figure | the bars carry the comparison, though the printed numbers extract as a table |
| Chart with a data table beside it (ICER p. 27) | both | take the numbers from the table |
| Big-number panel (EY p. 13) | figure | no rows and columns; extract number and caption pairs |
| Boxes captioned as a figure (CFPB p. 15) | left out of scoring | it reads as a 2 by 2 table |
| Quote or note in a box | text | the box is decoration |

Files: `rules.py` the rules; `examples.py` the six reports; `united.py` then `docs.py` label the United documents (`united_documents.csv`);
`pick.py` chose the pages to label; `server.py` is the labeling page (http://127.0.0.1:8797); `score.py` compares rules and labels.
Pages marked `test` in `pages.json` are only for `score.py --test`. Never change a rule because of one of them.

Known misses: charts stored as images without a "Figure" caption; pages of icons beside text and some forms are called tables; a few tables without drawn lines are missed.
