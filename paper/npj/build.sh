#!/bin/sh
# Builds main.pdf and supplementary.pdf (pdflatex + bibtex). The two documents cite each other's labels (xr-hyper),
# so both are compiled before the final passes. Figures: figures/README.md.
set -e
for d in main supplementary; do pdflatex -interaction=nonstopmode $d >/dev/null || true; done
for d in main supplementary; do bibtex $d >/dev/null || true; done
for i in 1 2; do for d in main supplementary; do pdflatex -interaction=nonstopmode $d >/dev/null || true; done; done
for d in main supplementary; do pdflatex -interaction=nonstopmode $d >/dev/null; done
