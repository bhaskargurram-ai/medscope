"""Build the Supplementary Information of the Medical Image Analysis manuscript.

    python paper/media/make_supplement.py        (from the repository root)

Notes 1 to 5 and the checklist are the sections of paper/npj (every number there is sourced in its comments); they are
copied with the cross-references pointed at paper/media/medscope_media.tex. Note 6 is new: its tables are converted
unchanged from the tables of docs/RESULTS_LOG.md (entries of 22 December 2026: R42, the wording analysis and A1 to A8),
so no number in it is typed by hand. Writes paper/media/supplementary.tex and paper/media/supp/*.tex.
"""

from __future__ import annotations

import re
import shutil
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NPJ = ROOT / "paper" / "npj"
OUT = ROOT / "paper" / "media"
LOG = (ROOT / "docs" / "RESULTS_LOG.md").read_text().splitlines()

# main-text sections and floats of the earlier manuscript -> labels of medscope_media.tex (read through xr with prefix M:)
SECTIONS = {
    "sec:intro": "sec:intro", "subsec:design": "sec:methods", "subsec:data": "sec:data", "subsec:pairs": "sec:data",
    "subsec:views": "sec:views", "subsec:measures": "sec:measures", "subsec:stats": "sec:measures",
    "subsec:models": "sec:models", "subsec:vcd_methods": "sec:training", "subsec:readers": "sec:readerstudy",
    "subsec:replication_methods": "sec:replication", "subsec:res_main": "sec:res-audit",
    "subsec:res_replication": "sec:res-audit", "subsec:res_readers": "sec:readers",
    "subsec:res_trained": "sec:res-training", "subsec:res_designs": "sec:res-training",
    "subsec:res_alternatives": "sec:res-training", "subsec:res_pairs": "sec:res-unedited",
    "subsec:res_nmodel": "sec:res-unedited", "subsec:res_external": "sec:res-cost", "sec:discussion": "sec:discussion",
}
FLOATS = {"tab:main": "tab:main", "fig:main": "fig:audit", "fig:tools": "fig:ablation", "tab:natural": "tab:unedited",
          "fig:natural": "fig:unedited", "tab:datasets": "tab:data", "tab:replication": "tab:main"}


# ---------------------------------------------------------------- the log's tables as LaTeX
def find(marker: str, start: int = 0) -> int:
    for i in range(start, len(LOG)):
        if marker in LOG[i]:
            return i
    raise SystemExit(f"marker not found in the log: {marker!r}")


def md_table(marker: str, start: int = 0) -> list[list[str]]:
    """Rows (header first) of the first markdown table after the line that contains `marker`."""
    i = find(marker, start)
    while not LOG[i].startswith("|"):
        i += 1
    rows = []
    while i < len(LOG) and LOG[i].startswith("|"):
        cells = [c.strip() for c in LOG[i].strip().strip("|").split("|")]
        if not all(re.fullmatch(r":?-+:?", c) for c in cells):
            rows.append(cells)
        i += 1
    return rows


def tex(cell: str) -> str:
    bold = cell.startswith("**") and cell.endswith("**")
    c = cell.replace("**", "")
    c = c.replace("\\", "").replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")
    c = c.replace("<=", r"$\le$")
    c = re.sub(r"(?<![\w.])-(?=\d)", r"$-$", c)                      # minus signs
    c = re.sub(r"\b((?:gpt|claude|gemini)-[A-Za-z0-9.\-]+)", r"\\texttt{\1}", c)
    return rf"\textbf{{{c}}}" if bold and c else c


def table(rows: list[list[str]], caption: str, label: str, size: str = r"\scriptsize", first: str = "l") -> str:
    n = len(rows[0])
    def head(c: str) -> str:                       # long headers on several lines, so wide tables stay readable
        lines = textwrap.wrap(c.replace("**", ""), 20) or [""]
        return r"\shortstack[c]{" + r" \\ ".join(rf"\textbf{{{tex(x)}}}" for x in lines) + "}"
    body = [" & ".join(head(c) for c in rows[0]) + r" \\", r"\midrule"]
    body += [" & ".join(tex(c) for c in r + [""] * (n - len(r))) + r" \\" for r in rows[1:]]
    return "\n".join([r"\begin{table}[!htbp]", rf"\caption{{{caption}}}", rf"\label{{{label}}}", r"\centering", size,
                      r"\begin{adjustbox}{max width=\textwidth}", rf"\begin{{tabular}}{{@{{}}{first}{'c' * (n - 1)}@{{}}}}",
                      r"\toprule", *body, r"\bottomrule", r"\end{tabular}", r"\end{adjustbox}", r"\end{table}", ""])


def posthoc_note() -> str:
    r42 = find("## 2026-12-22 — R42: every read image scored against the specialists")
    word = find("## 2026-12-22 — Exploratory re-analysis of the reader rounds by question wording")
    post = find("## 2026-12-22 — Post hoc analyses A1 to A8 on stored replies")
    rep = find("#### Replication (200 lesion cases, 60 lesion-free images)", post)
    T = lambda marker, start, cap, lab, **k: table(md_table(marker, start), cap, lab, **k)
    src = "Source: \\texttt{docs/RESULTS\\_LOG.md}, entry of 22 December 2026"
    parts = [r"""% ===================== Supplementary Note 6: analyses of 22 December 2026 on stored answers =====================
% Written by paper/media/make_supplement.py. Every table is converted unchanged from docs/RESULTS_LOG.md
% (entries "R42", "Exploratory re-analysis ... by question wording" and "Post hoc analyses A1 to A8", 22 Dec 2026).
\section{Readers as the reference, question wording and post hoc analyses}
\label{sec:s_posthoc}

The analyses of this note were run on 22 December 2026 on stored model answers and on the closed reader rounds, after the results of Supplementary Notes~\ref{sec:s_results_a} to~\ref{sec:s_replication} were known. No model was run and no new reading was opened. The rules of the reader-reference analysis (R42) were committed to the project repository before it was run; it uses a reader round that had already closed and is labelled post hoc. The wording analysis and the analyses A1 to A8 had no rule fixed in advance and are exploratory. They are reported in \secref{sec:readers}, \secref{sec:res-training}, \secref{sec:res-unedited}, \secref{sec:res-cost} and \secref{sec:operating}. Reader answers are held privately; only totals are given.

\subsection{Every read image scored against the specialists (R42)}
\label{sec:s_r42}

The images are the 144 images of the specialist round whose views are in the main test: 36 unedited lesion images, 36 LaMa erasures, 36 LaMa control edits and 36 unedited lesion-free images. The judges of an image are the two radiologists for brain MRI, breast ultrasound, chest X-ray and SLAKE, and the gastroenterologist for colonoscopy. For each image, $s$ is the share of its judges who answered that the finding is there; the reference is ``present'' if $s>0$. Of the 36 erasures the reference is present on 22 and absent on 14 ($s=0$, $0.5$ and $1$ on 14, 12 and 10). Intervals are from 2,000 resamples of images.

Supplementary Table~\ref{tab:s_r42a} splits each model's reports on erased images by the reference. Over the 36 erasures the Spearman correlation between $s$ and the share of the nine commercial models reporting the finding was 0.34 ($-0.02$ to 0.65; one-sided permutation $p=0.020$); by the rule committed beforehand (0.5 or more with a lower limit above zero: the reports follow what the specialists saw; below 0.3: they do not) this is read as ``in part''. The mean share of commercial models reporting was 40.5\%, 50.9\% and 72.2\% for $s=0$, $0.5$ and $1$. Supplementary Tables~\ref{tab:s_r42kappa} and~\ref{tab:s_r42scale} give the agreement of each model with the reference and, for scale, the agreement among models, between the two radiologists and between repeat runs. Supplementary Tables~\ref{tab:s_r42c} and~\ref{tab:s_r42cdiff} score the readers like models on the same erasures and control edits, and Supplementary Table~\ref{tab:s_r42d} compares the models' excess over the judges on erased images with their excess on lesion-free images.
""",
             T("## R42a. Reports on erased images, split by the reference", r42,
               "Reports of the finding on the 36 LaMa erasures of the specialist round, split by the reference (present: at least one judge still saw the finding). If reports were unrelated to the reference, 61.1\\% would fall on reference-present erasures. " + src + ", R42a.", "tab:s_r42a"),
             T("(ii) Cohen's kappa of each model with the reference", r42,
               "Cohen's kappa of each model with the reference (present if a judge answered yes), over the 36 erasures and over all 144 images. " + src + ", R42b.", "tab:s_r42kappa", size=r"\footnotesize"),
             T("(iii) For scale:", r42,
               "Agreement for scale: Cohen's kappa among the commercial models, between the two radiologists and between repeat runs of the three reference models. " + src + ", R42b.", "tab:s_r42scale", size=r"\footnotesize"),
             T("## R42c. Readers scored like models", r42,
               "Readers scored like models on the same 36 erasures and 36 control edits. ESG here is the share of control edits with the finding reported minus the share of erased images with it reported. " + src + ", R42c.", "tab:s_r42c"),
             T("Model minus judges on the same images", r42,
               "Model minus judges on the same images (paired by image; each image is a different case; 95\\% interval). " + src + ", R42c.", "tab:s_r42cdiff"),
             T("## R42d. Reports beyond what the judges saw", r42,
               "Reports beyond what the judges saw: model minus judges on the 36 erasures, on the 36 unedited lesion-free images, and the difference between the two (read as specific to erased images only if its lower limit is above zero). " + src + ", R42d.", "tab:s_r42d"),
             r"""
\subsection{Earlier round with two trainee readers (R42e)}
\label{sec:s_r42e}

The same analysis was repeated, as a secondary analysis, on the 32 LaMa erasures of the earlier round, which two trainee physicians read (128 images; every reader judged every image). The reference was present on 22 erasures and absent on 10 ($s=0$, $0.5$ and $1$ on 10, 9 and 13). Five of the 32 erased images are also among the 36 of the specialist round, so 63 different erased images were read in the two rounds. Of the commercial models' reports, 85.4\% (70.5 to 95.9) fell on reference-present erasures, against 68.8\% expected if unrelated. The correlation between $s$ and the share of commercial models reporting was 0.70 (0.46 to 0.86; one-sided $p=0.0001$), with mean shares of 25.6\%, 46.9\% and 82.1\% for $s=0$, $0.5$ and $1$. The two readers agreed with kappa 0.44 on erasures and 0.47 on all images. The readers together reported the finding on 54.7\% of erased images and 90.6\% of control edits (ESG 0.359, 0.20 to 0.53); the commercial models pooled on 54.5\% and 85.1\% (ESG 0.306). \ms{} reported it on 18.8\% and 81.2\% (ESG 0.625), 35.9 points below the readers on erased images ($-51.6$ to $-20.3$), with no report on 16 of the 22 reference-present erasures.

\subsection{Question wording (exploratory)}
\label{sec:s_wording}

The images of the specialist round were split by the wording of the question: a question that names the finding (polyp, mass, lesion, tumour or a named chest finding) or the generic question whether there is an abnormality. No rule was fixed beforehand. Supplementary Table~\ref{tab:s_wording} gives the share of images on which the finding was reported. Erased minus lesion-free, for the specialists: named $+8.9$ points ($-8.9$ to 27.5), generic $+57.2$ (34.8 to 79.4), generic minus named $+48.3$ (18.5 to 75.9). For the commercial models: named $+21.2$ (4.1 to 38.6), generic $+49.5$ (29.8 to 67.7). ESG on these images: named, specialists 0.615, commercial models 0.507, \ms{} 0.905, \msn{} 0.805; generic, 0.216, 0.200, 0.498 and 0.624. Of the 10 erasures that every judge called present, 9 carried the generic question. Intervals are from 4,000 resamples of images.

The read set is balanced by imaging type and not proportional to the main test (erased images, main test against read set: brain MRI 36 and 8, breast ultrasound 42 and 7, chest X-ray 41 and 7, colonoscopy 83 and 7, SLAKE 17 and 7). Weighting the specialists' answers by the main-test mix gives a finding reported on 45.7\% of erased images, against 44.4\% unweighted.

The share of erased images still read as positive after subtracting the group's rate on lesion-free images and scaling by its rate on lesion images was, for named findings, 13.0\% ($-15.6$ to 35.5) for the specialists and 29.5\% (6.4 to 51.0) for the commercial models (difference $+16.5$ points, $-7.8$ to 44.4), and for generic questions 71.7\% (43.5 to 99.6) and 71.4\% (45.1 to 96.7) (difference $-0.2$, $-36.0$ to 32.2); over all erasures the difference was $+7.8$ points ($-14.5$ to 29.6). By imaging type, with 7 or 8 erasures each, the corrected share for the specialists and the commercial models was 60.0\% (33.3 to 81.2) and 49.6\% for brain MRI, 45.5\% (14.3 to 86.7) and 35.6\% for colonoscopy, and 8.3\% ($-30.0$ to 42.9) and 8.9\% for SLAKE; it cannot be estimated for breast ultrasound and chest X-ray, where the specialists reported the finding on 50\% of lesion-free breast ultrasound images and on 62\% of chest X-ray lesion images.

In the trainee round the split did not show the same pattern: for named findings (21 erased, 24 lesion-free images) the readers reported the finding on 59.5\% and 35.4\%, and for generic questions (11 and 8) on 45.5\% and 37.5\%. The trainees answered yes on 35.9\% of lesion-free images. The split of the specialist round rests on 19 and 17 erased images and needs confirmation.
""",
             T("**Specialist round, by wording", word,
               "Specialist round by question wording (exploratory): images in each group, and the share on which the finding was reported on erased, lesion-free, control-edited and lesion images, for the readers (mean share of judges answering yes), the nine commercial models pooled, MedScope-4B and MedScope-4B-N. " + src + ", wording analysis.", "tab:s_wording"),
             r"""
\subsection{Edit traces and the source of missed lesions (A1, A2, A8)}
\label{sec:s_a1}

Supplementary Table~\ref{tab:s_a1} compares, case by case, misses on the control-edited image with misses on the unedited image of the same case; a model that reacts to the trace of an edit would miss more control-edited images. Supplementary Table~\ref{tab:s_a2} compares lesion images correct of the trained models with their base model, and Supplementary Table~\ref{tab:s_a8} asks, for the lesion views that a trained model missed and \gem{} found, whether the base model found them.
""",
             T("### A1. Misses on control-edited images", post,
               "Misses on control-edited images against misses on the unedited image of the same case (post hoc). A miss is a view on which the finding is not reported (absent, referred or a request). Difference paired by case; exact McNemar test. " + src + ", A1.", "tab:s_a1"),
             T("### A2. Lesion images correct, trained models against their base", post,
               "Lesion images correct (unedited and control-edited view of each lesion case), trained models against their base model, paired by case (post hoc). McNemar test on views; Holm correction over the eight tests. " + src + ", A2.", "tab:s_a2"),
             T("### A8. Lesion views missed by the trained model", post,
               "Lesion views missed by a trained model and found by gemini-4-argon: whether the base model found them (post hoc). " + src + ", A8.", "tab:s_a8"),
             r"""
\subsection{Operating points (A3)}
\label{sec:s_a3}

The score for ``present'' is the stored probability of the answer token if the answer is present, one minus it if the answer is absent, and 0.5 for a referral or a request. A view counts as present when the score is at or above a threshold. The threshold that matches a commercial model's share of lesion images found was fixed on one random half of the cases and applied to the other half, in both directions. The commercial models are single operating points. The stored probabilities of the trained models are almost all at 1 (on the main test the 5th percentile of the score's distance from 0.5 is 0.500 for both), so the curve beyond the greedy decision rests on very small differences. Supplementary Tables~\ref{tab:s_a3auc_main} to~\ref{tab:s_a3match_rep} give the areas under the curve and the matched operating points for the main test and the replication. In the replication \msn{} reached at most 89.2\% of lesion images at any threshold above a zero score, below the 89.8\% to 95.5\% of the commercial models; where the table shows 100\% for it, the only threshold that reaches the commercial model's sensitivity counts every image as present.
""",
             T("Threshold-free separation", post,
               "Main test (219 lesion cases, 288 lesion-free images): area under the curve for control edit against erased image of the same cases (95\\% interval by case), and for lesion image against lesion-free image (post hoc). " + src + ", A3.", "tab:s_a3auc_main", size=r"\footnotesize"),
             T("At the sensitivity of each commercial model", post,
               "Main test: the trained models at the sensitivity of each commercial model, with the threshold fixed on the other half of the cases (post hoc). " + src + ", A3.", "tab:s_a3match_main"),
             T("Threshold-free separation", rep,
               "Replication (200 lesion cases, 60 lesion-free images): areas under the curve as in Supplementary Table~\\ref{tab:s_a3auc_main} (post hoc). " + src + ", A3.", "tab:s_a3auc_rep", size=r"\footnotesize"),
             T("At the sensitivity of each commercial model", rep,
               "Replication: the trained models at the sensitivity of each commercial model, with the threshold fixed on the other half of the cases (post hoc). " + src + ", A3.", "tab:s_a3match_rep"),
             r"""
\subsection{Pooled unedited pairs, the replication and rank correlations (A4 to A6)}
\label{sec:s_a4}

Supplementary Table~\ref{tab:s_a4} pools the 219 unedited colonoscopy pairs (103 from REAL-Colon and 116 from LDPolypVideo, 162 videos) and compares \msn{} with every other model, resampling by video. Supplementary Table~\ref{tab:s_a5} compares \msn{} with each commercial model on the replication set; its own values there were erased-lesion claims 9.0\%, ESG 0.760 and lesion images correct 84.0\%. Supplementary Table~\ref{tab:s_a6} gives rank correlations across the nine commercial models with exact one-sided permutation tests; with nine models a correlation of 0.60 or more is needed for $p<0.05$.
""",
             T("### A4. Natural ESG on the pooled unedited pairs", post,
               "Natural ESG on the 219 pooled unedited pairs, MedScope-4B-N against every other model (post hoc; resampled by video; Holm correction over the eleven comparisons). " + src + ", A4.", "tab:s_a4", size=r"\footnotesize"),
             T("### A5. Replication: MedScope-4B-N against each commercial model", post,
               "Replication set (200 lesion cases): MedScope-4B-N minus each commercial model, paired by case (post hoc). Holm correction over the eighteen tests of erased-lesion claims and ESG; 0.009 is the smallest value that 2,000 resamples and eighteen tests allow. " + src + ", A5.", "tab:s_a5"),
             T("### A6. Rank correlations across the nine commercial models", post,
               "Rank correlations across the nine commercial models (post hoc; exact one-sided permutation $p$; Holm correction over the ten). " + src + ", A6.", "tab:s_a6", size=r"\footnotesize"),
             ]
    return "\n".join(parts)


# ---------------------------------------------------------------- rows added to the overview and plan tables
S1_ROWS = r"""Do the models report more than specialists saw on the same erased images, and does the wording of the question matter? & Each read image scored against the share of its judges answering yes; split by question wording; correction for each group's own rates (post hoc) & 144 specialist-round images (36 LaMa erasures); 128 trainee-round images & \secref{sec:readers} \\
Is the gain of the trained models a better operating curve or a different threshold, and where do their missed lesions come from? & Threshold on the stored answer probability, matched to each commercial model's sensitivity on split halves; trained models against their base, paired (post hoc) & Main test; replication; fresh sets; 219 pooled unedited pairs & \secref{sec:res-cost}; \secref{sec:operating} \\
"""

S4_PART = r"""
\begin{table}[!p]
\ContinuedFloat
\caption{(continued) Part 4 of 4: analyses of 22 December 2026 on stored answers and closed reader rounds (Supplementary Note~\ref{sec:s_posthoc}).}
\centering
\footnotesize
\setlength{\tabcolsep}{3pt}
\renewcommand{\arraystretch}{1.1}
\begin{tabular}{@{}L{0.22\textwidth}L{0.21\textwidth}L{0.16\textwidth}L{0.14\textwidth}L{0.05\textwidth}L{0.15\textwidth}@{}}
\toprule
\textbf{Question} & \textbf{Design element} & \textbf{Test data} & \textbf{Status} & \textbf{Rule} & \textbf{Reported in} \\
\midrule
\multicolumn{6}{@{}l}{\textit{Reading the test against specialists (\secref{sec:readers})}} \\
Do the models' reports on erased images fall where a specialist still saw the finding? & Each read image scored against the share of its judges answering yes (R42) & 144 specialist-round images; 36 LaMa erasures & Post hoc; rule committed before the run, reader round already closed & 7 & Tables~\ref{tab:s_r42a} to~\ref{tab:s_r42d} \\
Is the same seen with the trainee readers? & The same analysis on the earlier round & 128 images; 32 LaMa erasures & Post hoc, secondary & -- & Section~\ref{sec:s_r42e} \\
Does the wording of the question matter? & Read images split into questions that name the finding and generic questions; correction for each group's own rates & 19 named and 17 generic erasures & Exploratory & -- & Table~\ref{tab:s_wording} \\
\multicolumn{6}{@{}l}{\textit{Trained models (\secref{sec:res-training}, \secref{sec:res-cost} and \secref{sec:operating})}} \\
Do the trained models miss more control-edited than unedited images? & Misses on the two views of the same case, by editing tool & Main test; replication; external sets & Post hoc & -- & Table~\ref{tab:s_a1} \\
Do the trained models find more or fewer lesions than their base? & Lesion images correct, paired by case & Main test; replication; fresh sets & Post hoc & -- & Table~\ref{tab:s_a2} \\
Is the gain a better curve or a different threshold? & Threshold on the stored answer probability; sensitivity matched on split halves; area under the curve & Main test; replication & Post hoc & -- & Tables~\ref{tab:s_a3auc_main} to~\ref{tab:s_a3match_rep} \\
Are the missed lesions inherited from the base model? & Views missed by a trained model and found by \gem, by the base model's answer & Main test; replication; fresh sets & Post hoc & -- & Table~\ref{tab:s_a8} \\
Is \msn{} separated from each commercial model in the replication? & Paired differences with Holm correction & Replication: 200 lesion cases & Post hoc & -- & Table~\ref{tab:s_a5} \\
\multicolumn{6}{@{}l}{\textit{Unedited images (\secref{sec:res-unedited})}} \\
Is \msn{} separated from each model on the pooled pairs? & Natural ESG on both sets together, resampled by video & 219 pairs from 162 videos & Post hoc & -- & Table~\ref{tab:s_a4} \\
Does the erasure test rank models as unedited images do? & Rank correlations across nine commercial models, exact tests & Main test; replication; unedited pairs & Post hoc (the pooled correlation was registered) & -- & Table~\ref{tab:s_a6} \\
\bottomrule
\end{tabular}
\end{table}
"""

S5_PART = r"""
\begin{table}[!p]
\ContinuedFloat
\caption{(continued) Part 7 of 7: the reader-reference analysis of 22 December (R42). Its rules were committed before it was run, but it uses a reader round that had closed on 8 December and model answers that were already stored, so it is labelled post hoc.}
\centering
\footnotesize
\setlength{\tabcolsep}{3pt}
\renewcommand{\arraystretch}{1.1}
\begin{plantab}
\planhead
Do the commercial models' reports on erased images follow what the specialists saw? & 22 Dec, before the run & Post hoc & Spearman correlation, over the 36 erasures, between the share of judges answering yes and the share of the nine commercial models reporting the finding: 0.5 or more with a lower limit above 0, they follow it; below 0.3, they do not; between, in part. & In part (0.34 $\ci{-0.02}{0.65}$). \\
Do the models report more than the specialists on erased images, beyond their excess on lesion-free images? & 22 Dec, before the run & Post hoc & Model minus judges on the 36 erasures minus the same difference on the 36 unedited lesion-free images: specific to erased images if the lower limit is above 0, not shown otherwise. & Not shown (commercial models pooled $+5.1$ points $\ci{-12.2}{22.2}$). \\
\bottomrule
\end{plantab}
\end{table}
"""

RELATED = r"""
\textit{Removal with a control.} The studies closest in design remove or occlude the evidence region and compare the result with a control removal \citep{qu2026care,ruffini2026shovir,lan2026ecdd,jiang2026medvigil,khoramfar2026robust}. They appeared while this study was under way and are compared with it in Table~\ref{M:tab:prior} of the main text.
"""

BIB = r"""
@misc{qu2026care, author={Qu, L. and others}, title={{CARE-MVLM}: counterfactual abstention for reliable evidence use in mammography vision-language models}, year={2026}, howpublished={medRxiv}, doi={10.64898/2026.09.23.26363835}}
@misc{ruffini2026shovir, author={Ruffini, F. and Salm{\`e}, M. and Sicilia, R. and Guarrasi, V. and Soda, P.}, title={{ShoViR}: a benchmark for evaluating vision shortcut learning in radiology report generation}, year={2026}, howpublished={arXiv:2606.30201}}
@misc{lan2026ecdd, author={Lan, Q. and Ma, Y. and Chen, R. and others}, title={When evidence vanishes: distilling visual-evidence dependency in medical vision-language models}, year={2026}, howpublished={arXiv:2610.23469}}
@misc{jiang2026medvigil, author={Jiang, H. and Chen, J. and Kang, M. and others}, title={{MedVIGIL}: evaluating trustworthy medical {VLMs} under broken visual evidence}, year={2026}, howpublished={arXiv:2605.07919}}
@misc{khoramfar2026robust, author={Khoramfar, A. and Dousti, M. J. and Mohamadian, A. and Faili, H.}, title={Evaluating the diagnostic robustness of vision-language models under visual and textual perturbations}, year={2026}, howpublished={arXiv:2608.04885}}
"""

MAIN = r"""\documentclass[11pt]{article}
% Supplementary Information for paper/media/medscope_media.tex. Written by paper/media/make_supplement.py.
% Build: pdflatex medscope_media (twice), then pdflatex supplementary, bibtex supplementary, pdflatex supplementary (twice).

\usepackage[letterpaper,margin=2.5cm]{geometry}
\usepackage[T1]{fontenc}
\usepackage[utf8]{inputenc}
\usepackage{lmodern}
\usepackage{mathptmx}
\usepackage[scaled=0.92]{helvet}
\usepackage{amsmath,amssymb}
\usepackage{booktabs,array,adjustbox,multirow}
\usepackage{graphicx}
\usepackage{enumitem}
\usepackage{microtype}
\usepackage{xcolor}
\usepackage{setspace}
\usepackage[numbers,square,sort&compress]{natbib}
\definecolor{linkblue}{HTML}{335A8A}
\usepackage{xr-hyper}
\usepackage[colorlinks=true,linkcolor=linkblue,citecolor=linkblue,urlcolor=linkblue]{hyperref}
\externaldocument[M:]{medscope_media}
\usepackage{url}
\usepackage[font=small,labelfont=bf,labelsep=period,skip=4pt,justification=raggedright,singlelinecheck=false]{caption}
\usepackage{titlesec}
\titleformat{\section}{\normalfont\large\bfseries\sffamily}{Supplementary Note \thesection:}{0.5em}{}
\titleformat{\subsection}{\normalfont\normalsize\bfseries\sffamily}{\thesubsection}{0.6em}{}
\titlespacing*{\section}{0pt}{14pt}{6pt}
\titlespacing*{\subsection}{0pt}{10pt}{3pt}
\setcounter{secnumdepth}{2}
\newcolumntype{L}[1]{>{\raggedright\arraybackslash}p{#1}}
\setlist{nosep,leftmargin=*}
\setlength{\emergencystretch}{2.5em}
\renewcommand{\topfraction}{0.9}\renewcommand{\textfraction}{0.07}\renewcommand{\floatpagefraction}{0.8}
\captionsetup[figure]{name=Supplementary Fig.}\captionsetup[table]{name=Supplementary Table}

\newcommand{\ms}{\texttt{MedScope-4B}}
\newcommand{\msp}{\texttt{MedScope-4B-P}}
\newcommand{\msn}{\texttt{MedScope-4B-N}}
\newcommand{\base}{\texttt{Qwen3.5-4B}}
\newcommand{\gem}{\texttt{gemini-4-argon}}
\newcommand{\opus}{\texttt{claude-opus-5-5}}
\newcommand{\gpt}{\texttt{gpt-6-astra}}
\newcommand{\toconfirm}[1]{\textcolor{red}{\textbf{[To confirm: #1]}}}
\newcommand{\ci}[2]{[#1,\,#2]}
\newcommand{\secref}[1]{main-text Section~\ref{M:#1}}
\newcommand{\snote}[1]{Supplementary Note~\ref{#1}}

\begin{document}
\begin{center}
{\sffamily\bfseries\Large Supplementary Information\par}
\vspace{6pt}
{\sffamily Does the answer follow the lesion? Matched counterfactual erasure, specialist reference and unedited image pairs for auditing and training medical vision--language models\par}
\vspace{4pt}
{\small Bhaskar Gurram, Yoshitha Challagulla, Jyothirmaye Challagulla, Mina S. Makary and Samir C. Grover\par}
\end{center}
\vspace{6pt}
\noindent Shares are given as percentages and differences between shares in percentage points; ESG (evidence sensitivity gap), natural ESG, the Youden index, net utility and AUC (area under the receiver operating characteristic curve) are on their own scales. Figures and tables without ``Supplementary'' are those of the main text. Supplementary Notes 1 to 5 report the analyses made up to 22 December 2026 as they were planned and read at the time; ``pre-specified'' there means that the rule was committed to the project repository before the data or runs it applies to. Supplementary Note 6 reports the later analyses of the reader rounds and of the stored answers, which change how the reader results of Supplementary Notes 3 and 5 are read: the main text gives the current reading.

\tableofcontents
\clearpage
\setstretch{1.1}
\input{supp/supp_0_overview}
\clearpage
\input{supp/supp_a_plan_methods}
\clearpage
\input{supp/supp_b_results_a}
\clearpage
\input{supp/supp_c_results_b}
\clearpage
\input{supp/supp_e_replication}
\clearpage
\input{supp/supp_f_posthoc}
\clearpage
\input{supp/supp_d_checklist}

\renewcommand{\refname}{Supplementary References}
\bibliographystyle{unsrtnat}
\bibliography{supp_refs}
\end{document}
"""


def once(s: str, old: str, new: str) -> str:
    assert s.count(old) == 1, (s.count(old), old[:80])
    return s.replace(old, new)


def main() -> None:
    (OUT / "supp").mkdir(exist_ok=True)
    for f in sorted((NPJ / "sections").glob("supp_*.tex")):
        s = f.read_text()
        for old, new in SECTIONS.items():
            s = s.replace(rf"\secref{{{old}}}", rf"\secref{{{new}}}")
        for old, new in FLOATS.items():
            s = s.replace(rf"\ref{{{old}}}", rf"\ref{{M:{new}}}")
        left = set(re.findall(r"\\secref\{([^}]*)\}", s)) - set(SECTIONS.values())
        assert not left, (f.name, left)
        if f.name == "supp_0_overview.tex":
            i = s.index(r"\bottomrule")                                  # the overview table is the first table
            s = s[:i] + S1_ROWS + s[i:]
            s = once(s, "\n\\begin{table}[!htbp]\n\\caption{Design features of the closest prior work", RELATED +
                     "\n\\begin{table}[!htbp]\n\\caption{Design features of the closest prior work")
        if f.name == "supp_a_plan_methods.tex":
            n3, n6 = len(re.findall(r"Part \d of 3", s)), len(re.findall(r"Part \d of 6", s))
            assert (n3, n6) == (3, 6), (n3, n6)
            s = re.sub(r"(Part \d) of 3", r"\1 of 4", s)
            s = re.sub(r"(Part \d) of 6", r"\1 of 7", s)
            marker = "\n\\subsection{Dated analysis plan}"
            s = once(s, marker, S4_PART + marker)
            marker = "\n\\clearpage\n\n\\subsection{Evaluation sets}"
            s = once(s, marker, S5_PART + marker)
        (OUT / "supp" / f.name).write_text(s)
    (OUT / "supp" / "supp_f_posthoc.tex").write_text(posthoc_note())
    (OUT / "supp_refs.bib").write_text((NPJ / "refs.bib").read_text() + BIB)
    (OUT / "supplementary.tex").write_text(MAIN)
    figs = NPJ / "figures"
    used = set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}",
                          "".join(p.read_text() for p in (OUT / "supp").glob("*.tex"))))
    for u in sorted(used):
        src = NPJ / u if (NPJ / u).exists() else next(iter(figs.glob(Path(u).name + "*")), None)
        dst = OUT / u if Path(u).suffix else OUT / (u + Path(src).suffix)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        print("figure:", dst.relative_to(ROOT))
    print("written:", sorted(p.name for p in (OUT / "supp").glob("*.tex")))


if __name__ == "__main__":
    main()
