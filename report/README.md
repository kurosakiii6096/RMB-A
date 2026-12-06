# Assignment Report

`作业01-暗曜行情实践报告.pdf` is the submitted report. Its XeLaTeX source is in `source/main.tex`, with the template font files in `source/fonts/`.

Compile from the source directory with XeLaTeX:

```bash
cd report/source
xelatex main.tex
xelatex main.tex
```

## A-Share Disclosure Demo

- `disclosures_editorial.png` shows the current news edition with its lead story, briefs, and ranked hotspot sidebar.
- `multisource_hot_search.png` shows the merged news/research feed, source counts, heat scores, and live hotspot search.
- `600519_newsfeed.png` shows the categorized announcement feed with extracted dividend and earnings facts.
- `600519_demo_original.png` shows the original text extracted from the CNINFO PDF.
- `600519_demo_cleaned.png` shows the cleaned text view for the same announcement.
- `600519_demo_dedup.png` shows the UI after a repeated fetch, with the duplicate count.

The second pass refreshes references and links. The repository excludes intermediate LaTeX files.
