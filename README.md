# 500k pages Demo

The pdfs come from a crawl of www.uhc.com. There are 4400 pdf files and 544k pages. 

How to build a RAG system for 1M pages with a limited budget. 

1) Categorize and group the 4400 pdfs. 
The 4,429 PDFs total 544,590 pages. I summed the page counts from similar_harness_features.json, which has a count for every PDF.

Median: 8 pages per PDF.
Longest: 7,420 pages. The next four are 7,184, 6,264, 4,972 and 4,592, all provider directories (NC, KS, TX and IN).
Skew: 164 PDFs are over 1,000 pages, and together they hold 356,098 pages, about 65% of the total. The other 4,265 PDFs hold 188,492 pages.

1) similar_harness_scan.py reads every PDF and writes similar_harness_features.json. It's slow (a pool of 9 processes over 4,429 PDFs). You only need it again if the PDFs change.
2) similar_harness_report.py writes similar_harness_spec.md, the ranked group table. It's optional for making folders, because the next steps don't read it. similar_harness_groups.py only checks it against what it recomputes.
3) similar_harness_groups.py is a read-only check. It prints the groups, confirms the ranking is repeatable and compares the result to the built folders.
4) make_group_dirs.py --tail --write creates the missing group-NN-* folders. It needs the features file from step 1, because it recomputes the groups from it. Run it without --write first to see what it would create.











There is a streamlit app here but I removed the docs. README.md files written by AI are incomprenhensble. 