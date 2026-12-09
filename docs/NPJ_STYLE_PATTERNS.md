# npj Digital Medicine: how published papers are built

Source: 127 npj Digital Medicine research Articles (2025–2026) read in full from PubMed Central, found through two
PubMed searches (journal = npj Digit Med; LLM/VLM evaluation and medical-imaging AI). 46 of them are evaluation or
benchmark papers like ours and are reported separately where they differ. This file is about form and language
only. It changes no result, method or benchmark of ours.

## 1. Length and shape

| Part | Median (IQR) | 46 evaluation papers | Ours now (v6) | Target for ours |
| --- | --- | --- | --- | --- |
| Title | 12 words (10–14) | 12 | — | ≤15 words (journal rule) |
| Abstract | 194 words (164–207) | 177 | ~300 | ~150–180, one paragraph |
| Introduction | 690 words | 700 | 666 + 550 related work | ~700, related work folded in |
| Results | 2,361 words | ~2,400 | ~5,200 | ~2,800–3,200 |
| Discussion | 1,471 words | ~1,400 | ~1,800 | ~1,400 |
| Main text (I + R + D) | 4,583 (3,759–6,041) | 4,533 | ~8,200 | ~5,000–5,500 |
| Methods | 2,310 words | — | ~3,300 | ~2,500–3,000 |
| Figures | 6 (4–8) | 6 | 4 main | 6 |
| Tables | 4 (2–7) | — | 9 main | 3–4 |
| Results subsections | 8 | 7 | — | 7–8 |

Section order Introduction, Results, Discussion, Methods in 125 of 127. Introduction and Discussion have no
subheadings; there is no separate Related Work, Limitations or Conclusion section.

## 2. Title

- Declarative or descriptive, 10–14 words. 28% use a colon ("Name: what it does"); none is a question.
- Typical forms: "Physicians and artificial intelligence diverge in evaluating large language models on real
  clinical cases"; "Safety and accuracy diverge across deployment conditions in clinical large language models";
  "Structured reasoning failures compromise LLM interpretation of clinical oncology notes".
- A finding stated as a sentence fragment is the most common form among the evaluation papers.

## 3. Abstract (one paragraph, no headings)

The usual sequence, one or two sentences each:
1. Context and the gap ("… yet whether X remains unclear").
2. What was done, opening with "Here, we …" / "In this study, we …" / "We introduce …" (58% of abstracts).
3. Scale: datasets, number of models, cases, readers.
4. Two to four main numbers (54% give %; 13% a CI; 20% a p-value).
5. One sentence on the main caveat or the contrast ("However, …").
6. Closing sentence on what it means for practice ("These findings suggest …").

## 4. Introduction

- Three to five paragraphs: clinical setting → what current models do → why current evaluation misses the
  problem (prior work cited here, not in a separate section) → "To address this gap, we …" / "Here, we …" →
  often a short list of contributions (35%).
- Usually ends with what the study did, sometimes with one sentence on the main finding. Fig. 1 is cited here.

## 5. Results

- Opens with a short subsection describing the data or cohort ("Study overview", "Cohort characteristics",
  "Benchmark construction").
- Subheadings are short topic labels or short findings ("Overall performance across models", "Robustness to …",
  "External validation", "Reader study"); about 3% are full sentences.
- Each subsection: one paragraph that states the comparison and the number, figure or table cited in
  parentheses, then detail. Numbers given as value with 95% CI in brackets or parentheses.
- Ends with robustness, external validation, ablation or reader subsections.

## 6. Discussion (no subheadings)

- Paragraph 1 restates the main findings: "In this study, we …" (most common), "This study …", "Our study
  provides evidence that …", sometimes "two principal findings. First, … Second, …".
- Paragraphs 2–5: each finding set against prior work and what it means clinically.
- One limitations paragraph (97% have it), usually opening "This study has several limitations." or
  "Several limitations should be acknowledged.", then "First, … Second, … Third, …", each with what was done
  about it or what remains.
- Last paragraph: future work (77%) and a closing sentence; 52% begin it "In conclusion," / "In summary," /
  "Overall,".

## 7. Methods

- Subheadings, in roughly the order a reader needs them: data sources and ethics → benchmark or case
  construction → models evaluated (exact versions, access dates, settings) → evaluation protocol → metrics →
  reader study → statistical analysis (last).
- Statistics subsection names the test, the CI method (bootstrap in 54/127), correction for multiple comparisons
  where used (Bonferroni 15/127) and the software.
- Pre-registration is rare (2/127) and reader studies are uncommon (8/127): both are strengths of ours and should
  be stated plainly in Methods and once in the abstract.

## 8. Figures

What the 127 papers show (766 legends):
- Fig. 1 is a study overview or design schematic in 91 of 130 papers. Then results figures, one main message per
  figure, usually several panels.
- Common panel types: line plots, bar charts, ROC curves, real image examples, heatmaps, box/violin plots,
  forest plots, confusion matrices.
- Panels are labelled with bold lower-case letters (a, b, c). The legend opens with a one-sentence title, then
  describes each panel in turn ("a, … b, …"), and states n, what the points and error bars are ("Error bars show
  95% confidence intervals from 2,000 bootstrap resamples"), and defines every abbreviation. Median legend 79 words
  (IQR 49–124); the journal limit is 350.
- Real image examples are shown as images from the data, not drawings.

House rules for print (Nature Portfolio figure guide): vector PDF/EPS; width 89 mm (one column) or 183 mm (two
columns); sans-serif (Arial/Helvetica) 5–7 pt; RGB; panel letters 8 pt bold; no title inside the figure; no
colour-only coding.

Where ours stand: all figures are already made by code (`paper/v6/figures/make_figures_v6.py`,
`make_fig4_natural.py`, matplotlib; Fig. 1 in TikZ) with every value copied from `docs/RESULTS_LOG.md`, drawn at
183 mm, 7 pt sans-serif, colour-blind-safe palette, bold lower-case panel letters. That is the practice above. To do:
- Fig. 1b: the colonoscopy pair is drawn schematically. Replace it with a real frame pair from REAL-Colon or
  LDPolypVideo if the licence allows publication of frames; otherwise use a real case from a dataset that does.
- New figure for the external replication (R35) and repeat runs (R34), drawn by the same script from the results
  log, with the pre-registered threshold shown as a dashed line.
- Six main figures in total; the rest go to the Supplementary Information.

## 9. Tables

- Median 4 main tables. Nature style: no vertical rules, three horizontal rules, units in the column head, values
  with 95% CI in brackets, a footnote that expands every abbreviation and says what bold or symbols mean.
- Typical main tables: datasets/benchmark composition, models evaluated, main results, external validation.
  Everything else goes to Supplementary Tables.
- For ours: keep about four in the main text (benchmark composition; models and settings; main results; external
  replication). The comparison with earlier benchmarks moves into the Introduction text or the Supplement.

## 10. Language

- Plain, declarative, past tense for what was done and found; present tense for what it means.
- Words used often but best kept rare in ours: "Notably" (89/127 papers), "Importantly" (63), "novel" (50),
  "state-of-the-art" (48). Use none of them more than once; avoid "novel" and "state-of-the-art".
- "To our knowledge" (14/127) is acceptable once, for a claim that was checked.
- Hedged clinical wording: "may support", "should be validated before", "suggests".
- Model names and versions exactly as called, with access dates in Methods.

## 11. Back matter (journal order)

Data availability; Code availability; Acknowledgements; Author contributions (initials); Competing interests;
References (≤60); Figure legends.

## 12. Closest papers to model ours on

- 10.1038/s41746-026-03455-y — Safety and accuracy diverge across deployment conditions in clinical LLMs
  (benchmark, 34 models, topic-label results headings, long limitations paragraph).
- 10.1038/s41746-026-02951-5 — Structured reasoning failures in LLM interpretation of oncology notes
  (error taxonomy, replication on a newer model).
- 10.1038/s41746-026-03133-z — Multicenter evaluation of four LLMs for spine imaging diagnosis (repeat runs,
  cross-institution validation, 10 short results headings).
- 10.1038/s41746-026-03030-5 — Intersectional fairness in vision-language models for medical images
  (method plus external validation).
- 10.1038/s41746-026-02942-6 — Physicians and AI diverge in evaluating LLMs (reader study design).
- 10.1038/s41746-026-02674-7 — AgentClinic (agent benchmark).
