# arXiv: next version of 2611.13006 (adds an author and a co-author's review)

Upload `medscope_arxiv_v4_source.tar.gz` (medscope.tex, medscope.bbl, elsarticle.cls, figures/*.pdf) as a replacement.
Checked: compiles from the tarball alone with pdflatex, 66 pages (main text and references 20, supplement 46), no
undefined references, no Type 3 fonts. `medscope_arxiv_v4.pdf` is the same build. No placeholders, no coloured text;
made from `paper/v6` without the source comments.

## Title

Answers of vision-language models persist after lesions are erased from medical images: a matched counterfactual evaluation

## Authors

Bhaskar Gurram, Yoshitha Challagulla, Jyothirmaye Challagulla, Mina S. Makary, Samir C. Grover

## Comments

v4: adds an author; answers reported by type (present, absent, referred, better image requested) and specialists' uncertain readings reported separately. 66 pages (main text 20, supplement 46), 5 figures. Code and analysis plan: https://github.com/bhaskargurram-ai/medscope

## Abstract (plain text, 1529 characters; arXiv limit 1,920)

Medical vision-language models (VLMs) are tested on unaltered images, where a correct answer cannot show use of the image. We erased each lesion by inpainting, made a matched control edit elsewhere and asked one yes/no question per view (507 cases, five public sources). The evidence sensitivity gap (ESG), the share of erased minus control-edited images answered "absent" or referred, is zero for constant answers and pure edit detectors. Nine commercial VLMs, correct on 82.9% to 88.8% of lesion images, reported the finding on 41.1% to 61.6% of 219 erased images (ESG 0.269 to 0.470), 9.0% to 30.9% of 288 lesion-free images and no blank image. MedScope-4B, trained on such views, reported 9.6% (ESG 0.758, 95% CI 0.701 to 0.815) while correct on 84.9%. On a fresh external set it reported 8.3% against 31.5% to 42.3% for three reference models, with fewer lesion images correct (47.6% against 74.1% for gemini-4-argon). On 103 unedited same-patient colonoscopy pairs it showed no advantage (natural ESG 0.243, as its base model). A post hoc variant trained with unedited images (MedScope-4B-N) had natural ESG 0.612 at a new hospital, above two reference models but not the third, and reported 22.0% of erased lesions on the fresh external set. On 20 of 36 erasures that specialists accepted, the nine VLMs still reported the finding on 43.3% (95% CI 31.7 to 56.1) and MedScope-4B on 1. Matched erasure tests whether an answer depends on the finding; gains on edited images did not consistently carry over to unedited images.
