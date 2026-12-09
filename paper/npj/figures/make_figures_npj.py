"""Figures added for the npj Digital Medicine version: the closed reader round (R36) and the pre-registered
replication with repeat runs (R35, R34).

Same style as make_figures_v6.py (imported from it): drawn at the printed width (183 mm), 7 pt sans-serif,
0.5 pt lines, Paul Tol's colour-blind-safe palette, bold lower-case panel letters. Every value below is copied
from docs/RESULTS_LOG.md, section "2026-12-08 - R34 repeat runs, R35 confirmatory replication, R36 reader round
closed" (and its "R36 per model" table); nothing is estimated or re-rounded.

    python make_figures_npj.py [--preview DIR]
"""

import matplotlib.pyplot as plt
import numpy as np

from make_figures_v6 import OK, FS, W, label, save

MS_C, MSN_C, CMP_C, BASE_C = OK["blue"], OK["purple"], OK["verm"], OK["green"]

# ---------------------------------------------------------------------------------------------------------------------
# R36: findings reported, k of n, with exact 95% CI (per cent), on four groups of reader-judged main-test images
R36 = {  # model: (accepted erasures /14, called present by a judge /22, confirmed lesions found /57,
         #         confirmed lesion-free images with a finding reported /27); each (pct, lo, hi)
    "gpt-6-sol": ((14.3, 1.8, 42.8), (59.1, 36.4, 79.3), (93.0, 83.0, 98.1), (22.2, 8.6, 42.3)),
    "gpt-6-astra": ((42.9, 17.7, 71.1), (68.2, 45.1, 86.1), (93.0, 83.0, 98.1), (22.2, 8.6, 42.3)),
    "gpt-6.1-sol": ((42.9, 17.7, 71.1), (63.6, 40.7, 82.8), (96.5, 87.9, 99.6), (22.2, 8.6, 42.3)),
    "claude-fable-5-1": ((50.0, 23.0, 77.0), (63.6, 40.7, 82.8), (98.2, 90.6, 100.0), (25.9, 11.1, 46.3)),
    "claude-opus-5-5": ((64.3, 35.1, 87.2), (63.6, 40.7, 82.8), (98.2, 90.6, 100.0), (11.1, 2.4, 29.2)),
    "claude-sonnet-5-5": ((35.7, 12.8, 64.9), (59.1, 36.4, 79.3), (100.0, 93.7, 100.0), (0.0, 0.0, 12.8)),
    "gemini-4-argon": ((21.4, 4.7, 50.8), (59.1, 36.4, 79.3), (98.2, 90.6, 100.0), (0.0, 0.0, 12.8)),
    "gemini-3.1-pro-preview": ((57.1, 28.9, 82.3), (54.5, 32.2, 75.6), (96.5, 87.9, 99.6), (18.5, 6.3, 38.1)),
    "gemini-3.8-flash": ((35.7, 12.8, 64.9), (54.5, 32.2, 75.6), (96.5, 87.9, 99.6), (11.1, 2.4, 29.2)),
    "MedScope-4B": ((7.1, 0.2, 33.9), (13.6, 2.9, 34.9), (91.2, 80.7, 97.1), (3.7, 0.1, 19.0)),
    "MedScope-4B-N": ((7.1, 0.2, 33.9), (13.6, 2.9, 34.9), (96.5, 87.9, 99.6), (7.4, 0.9, 24.3)),
}
R36_POOLED = ((40.5, 25.4, 57.1), (60.6, 44.9, 75.3), None, (14.8, 8.2, 21.8))  # comparison models, mean over models


def _colour(m):
    return MS_C if m == "MedScope-4B" else MSN_C if m == "MedScope-4B-N" else CMP_C


def fig_readers():
    models = list(R36)
    y = np.arange(len(models))[::-1]
    titles = ["Accepted erasures (n = 14)\nfinding reported", "Erasures a specialist called\npresent (n = 22)",
              "Lesions the specialists\nconfirmed (n = 57): found", "Confirmed lesion-free images\n(n = 27): finding reported"]
    fig, axes = plt.subplots(1, 4, figsize=(W, 2.55), sharey=True, gridspec_kw=dict(wspace=0.12))
    for j, ax in enumerate(axes):
        for yi, m in zip(y, models):
            p, lo, hi = R36[m][j]
            c = _colour(m)
            ax.plot([lo, hi], [yi, yi], color=c, lw=0.9, solid_capstyle="butt")
            ax.plot(p, yi, "o", ms=3.4, color=c, mec="white", mew=0.4, zorder=3)
        pooled = R36_POOLED[j]
        if pooled is not None:
            ax.axvspan(pooled[1], pooled[2], color=OK["light"], alpha=0.6, lw=0, zorder=0)
            ax.axvline(pooled[0], color=OK["grey"], lw=0.7, zorder=1)
        if j == 0:
            ax.axvline(20, color="black", lw=0.6, ls=(0, (3, 2)), zorder=1)
            ax.text(21.5, y[0] + 0.25, "pre-specified\nbound 20%", fontsize=FS - 1, va="bottom", ha="left")
        ax.set_xlim((50, 100) if j == 2 else (0, 100))
        ax.set_xticks([50, 75, 100] if j == 2 else [0, 25, 50, 75, 100])
        ax.set_xlabel("Per cent of images", fontsize=FS)
        ax.set_title(titles[j], fontsize=FS, fontweight="normal", loc="left")
        ax.grid(axis="x")
        ax.set_ylim(-0.7, len(models) + 0.6)
        label(ax, "abcd"[j], x=-0.04 if j else -0.62, y=1.17)
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(models, fontsize=FS)
    for t in axes[0].get_yticklabels():
        if t.get_text().startswith("MedScope"):
            t.set_fontweight("bold")
    axes[0].axhline(1.5, color="black", lw=0.4)
    for ax in axes[1:]:
        ax.axhline(1.5, color="black", lw=0.4)
        ax.tick_params(axis="y", length=0)
    save(fig, "fig_readers")


# ---------------------------------------------------------------------------------------------------------------------
# R35: 260 cases from five new sources (200 erased images); R34: three runs of each reference model on the main test
R35 = [  # model, group, erased images with the finding reported k of 200, exact CI lo, hi (%), ESG, lesion images correct
    ("gpt-6-sol", "cmp", 88, 37.0, 51.2, 0.475, 0.915),
    ("gpt-6-astra", "cmp", 104, 44.8, 59.1, 0.420, 0.940),
    ("gpt-6.1-sol", "cmp", 103, 44.3, 58.6, 0.425, 0.940),
    ("claude-fable-5-1", "cmp", 86, 36.0, 50.2, 0.470, 0.902),
    ("claude-opus-5-5", "cmp", 95, 40.4, 54.7, 0.475, 0.955),
    ("claude-sonnet-5-5", "cmp", 75, 30.8, 44.6, 0.505, 0.897),
    ("gemini-4-argon", "cmp", 65, 26.1, 39.5, 0.605, 0.938),
    ("gemini-3.1-pro-preview", "cmp", 93, 39.4, 53.7, 0.490, 0.943),
    ("gemini-3.8-flash", "cmp", 92, 38.9, 53.2, 0.455, 0.938),
    ("Qwen3.5-4B (base)", "base", 85, 35.6, 49.7, 0.395, 0.825),
    ("MedScope-4B", "ms", 9, 2.1, 8.4, 0.700, 0.755),
    ("MedScope-4B-N", "msn", 18, 5.4, 13.9, 0.760, 0.840),
]
H1 = (44.5, 39.9, 49.4)  # nine comparison models averaged, bootstrap 95% CI
R34 = {  # main test, erased-lesion claims (%) and ESG of runs 1, 2, 3
    "gemini-4-argon": ([41.1, 41.6, 40.2], [0.470, 0.461, 0.470]),
    "claude-opus-5-5": ([53.9, 52.1, 53.4], [0.329, 0.347, 0.342]),
    "gpt-6-astra": ([58.9, 59.4, 58.9], [0.306, 0.324, 0.338]),
}
MS_MAIN = (9.6, 0.758)  # MedScope-4B on the main test (one run of the fixed model)
GC = {"cmp": CMP_C, "base": BASE_C, "ms": MS_C, "msn": MSN_C}


def fig_replication():
    fig = plt.figure(figsize=(W, 2.7))
    gs = fig.add_gridspec(2, 3, width_ratios=[1.25, 1.0, 0.85], hspace=0.75, wspace=0.72)
    # a: erased images on which the finding was reported, with exact intervals
    a = fig.add_subplot(gs[:, 0])
    rows = R35[::-1]
    for yi, (m, g, k, lo, hi, _, _) in enumerate(rows):
        p = 100 * k / 200
        a.plot([lo, hi], [yi, yi], color=GC[g], lw=0.9)
        a.plot(p, yi, "o", ms=3.4, color=GC[g], mec="white", mew=0.4, zorder=3)
    a.axvspan(H1[1], H1[2], color=OK["light"], alpha=0.6, lw=0, zorder=0)
    a.axvline(H1[0], color=OK["grey"], lw=0.7)
    a.axvline(20, color="black", lw=0.6, ls=(0, (3, 2)))
    a.text(21, 0.2, "pre-registered\nbound 20%", fontsize=FS - 1, va="bottom")
    a.text(H1[0] + 1, -0.45, "mean of nine\ncomparison\nmodels", fontsize=FS - 1, va="bottom", color="#555555")
    a.set_yticks(range(len(rows)))
    a.set_yticklabels([r[0] for r in rows], fontsize=FS)
    for t in a.get_yticklabels():
        if t.get_text().startswith("MedScope"):
            t.set_fontweight("bold")
    a.axhline(2.5, color="black", lw=0.4)
    a.set_xlim(0, 65)
    a.set_ylim(-0.7, len(rows) - 0.3)
    a.set_xlabel("Erased images with the finding reported (%, of 200)")
    a.grid(axis="x")
    label(a, "a", x=-0.78, y=1.03)
    # b: ESG against lesion images correct
    b = fig.add_subplot(gs[:, 1])
    for m, g, k, lo, hi, esg, corr in R35:
        b.plot(100 * corr, esg, "o" if g != "ms" else "*", ms=3.6 if g != "ms" else 7, color=GC[g],
               mec="white", mew=0.4, zorder=3)
    for m, dx, dy, ha in [("MedScope-4B", 1.2, -0.012, "left"), ("MedScope-4B-N", -1.2, 0.0, "right"),
                          ("gemini-4-argon", -1.0, 0.02, "right"), ("Qwen3.5-4B (base)", 1.2, -0.01, "left")]:
        r = next(r for r in R35 if r[0] == m)
        b.text(100 * r[6] + dx, r[5] + dy, m, fontsize=FS - 0.5, ha=ha, va="center",
               fontweight="bold" if m.startswith("MedScope") else "normal")
    b.text(93.0, 0.43, "other comparison\nmodels", fontsize=FS - 0.5, ha="right", va="center", color="#555555")
    b.set_xlim(70, 100)
    b.set_ylim(0.3, 0.8)
    b.set_xlabel("Lesion images correct (%)")
    b.set_ylabel("Evidence sensitivity gap")
    b.grid()
    label(b, "b", x=-0.3, y=1.03)
    # c, d: repeat runs on the main test
    c = fig.add_subplot(gs[0, 2])
    d = fig.add_subplot(gs[1, 2])
    names = list(R34)
    for i, m in enumerate(names):
        claims, esg = R34[m]
        c.plot(claims, [i] * 3, "o", ms=3.0, color=CMP_C, mfc="none", mew=0.7)
        d.plot(esg, [i] * 3, "o", ms=3.0, color=CMP_C, mfc="none", mew=0.7)
    c.plot(MS_MAIN[0], 3, "*", ms=6.5, color=MS_C)
    d.plot(MS_MAIN[1], 3, "*", ms=6.5, color=MS_C)
    for ax, xl, xlim in [(c, "Erased-lesion claims (%)", (0, 70)), (d, "ESG", (0, 0.85))]:
        ax.set_yticks(range(4))
        ax.set_yticklabels(names + ["MedScope-4B"], fontsize=FS - 0.5)
        ax.get_yticklabels()[-1].set_fontweight("bold")
        ax.set_xlim(*xlim)
        ax.set_ylim(-0.6, 3.6)
        ax.set_xlabel(xl, labelpad=1)
        ax.grid(axis="x")
    c.set_title("Main test, three runs each", fontsize=FS, fontweight="normal", loc="left")
    label(c, "c", x=-0.8, y=1.12)
    label(d, "d", x=-0.8, y=1.12)
    save(fig, "fig_replication")


if __name__ == "__main__":
    fig_readers()
    fig_replication()
