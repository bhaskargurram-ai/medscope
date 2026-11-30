# arXiv: new version of 2611.13006 (or a new submission)

Upload `medscope_arxiv_v3_source.tar.gz` (medscope.tex, medscope.bbl, elsarticle.cls, figures/*.pdf). arXiv compiles
it with pdflatex and uses medscope.bbl, so no bibtex run is needed. Checked: compiles from the tarball alone, 65 pages
(main text and supplement), no undefined references, no Type 3 fonts. `medscope_arxiv_v3.pdf` is the same build.

This version has no placeholders, no coloured text and no AI-use section. It is made from `paper/v6` (the journal
version, which keeps the author checks) without the source comments.

## Title

Answers of vision-language models persist after lesions are erased from medical images: a matched counterfactual evaluation

## Authors

Bhaskar Gurram, Yoshitha Challagulla, Jyothirmaye Challagulla, Samir C. Grover

## Comments

v3: new title and authors. Adds results from board-certified specialist readers, unedited same-patient colonoscopy pairs, a post hoc model trained on unedited images, and the full dated analysis plan. 65 pages (main text 20, supplement 45), 5 figures. Code and analysis plan: https://github.com/bhaskargurram-ai/medscope

## Categories (as v1; the primary cannot be changed in a replacement)

Primary cs.CV; cross-lists cs.CL, cs.AI, eess.IV

## Abstract (plain text, 1538 characters; arXiv limit 1,920)

Medical vision-language models (VLMs) are tested on unaltered images, where a correct answer cannot show use of the image. We erased each lesion by inpainting, made a matched control edit elsewhere and asked one yes/no question per view (507 cases, five public sources). The evidence sensitivity gap (ESG), the share of erased minus control-edited images answered "absent" or referred, is zero for constant answers and pure edit detectors. Nine commercial VLMs, correct on 82.9% to 88.8% of lesion images, reported the finding on 41.1% to 61.6% of 219 erased images (ESG 0.269 to 0.470), 9.0% to 30.9% of 288 lesion-free images and no blank image. MedScope-4B, trained on such views, reported 9.6% (ESG 0.758, 95% CI 0.701 to 0.815) while correct on 84.9%. On a fresh external set it reported 8.3% against 31.5% to 42.3% for three reference models, with fewer lesion images correct (47.6% against 74.1% for gemini-4-argon). On 103 unedited same-patient colonoscopy pairs it showed no advantage (natural ESG 0.243, as for its base model). A post hoc variant also trained on unedited images (MedScope-4B-N) had natural ESG 0.612 at a hospital not used in training, above two reference models but not shown to exceed the third, and reported 22.0% of erased lesions on the fresh external set. On 20 of 36 erasures that specialists accepted, the nine VLMs still reported the finding on 43.3% (95% CI 31.7 to 56.1) and MedScope-4B on 1. Counterfactual training reduced persistence on edited images; unedited pairs beyond colonoscopy are needed.
