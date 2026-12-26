# Experiments added after the external review (pre-registration)

Committed before any of these experiments ran. They answer an external review of the manuscript (15 Nov 2026).
Each is reported whatever its outcome. None changes the reported model (MedScope-4B = v4 stage 3) or reuses a test
set for selection: R1 and R2 are screened on the validation dev set only; R3 and R4 are measurements; R5 is a new
reader study.

Lead 2 of `docs/PILOTS_v9.md` (vision adapters) was closed after its one declared retry (notebook 39d). R2 below is
a **new** experiment prompted by the review, declared here, not a further retry under the v9 plan.

## R1. A CORAL-style comparator: hard-negative image swaps

**Question.** CORAL (Zafar et al., arXiv:2607.03647) trains a medical VLM to change its answer when the whole image
is swapped for a CLIP-retrieved hard negative. Its weights are not public. Does that training signal, added to our
pipeline, raise held-out discrimination?

**Arm `v4q_hns_s0` (name in the screen: `hardneg`).** Exactly the replay-only control `v4q_sftc_s0` (the stage-1
recipe `v4_s1` continued on the same 3,000 triplet cases, same order, same replay, lr 2e-5, grad-accum 8, seed 0)
plus one term: for each case, the most similar lesion-free training image of the same source and another patient
(CLIP `openai/clip-vit-base-patch32` cosine similarity < 0.995; `scripts/build_hardneg.py`) is scored with the
case's question and candidate replies, and `0.5 * softplus(2 - (s(original) - s(swap)))` is added (the answer must
not stay "present" when the image is swapped). The paired-view weights of CMCC are 0.

**Screen.** Generated agent answers on the validation dev set (the stage-0 views: original, LaMa and TELEA erasure,
control and ring edits, lesion-free images), arm vs the replay-only control, paired by case
(`medscope/fw/review.py`, `scripts/fw_review.py`).

**Rule (point estimates).** Passes if TELEA ESG rises by at least 0.03, LaMa ESG does not fall by more than 0.02,
unedited lesions found do not fall by more than 0.03, and lesion-free claims do not rise by more than 0.03.
A pass justifies a three-seed confirmation on the held-out tools; it does not change the paper's model.

## R2. Can a gently adapted vision encoder see more?

**Question.** The paper attributes the remaining limit to perception with a frozen general-domain encoder. Does
adapting the vision encoder with layer-wise learning-rate decay improve perception (lesions found on unedited
images) without losing discrimination?

**Arm `v4_vlrd_s0` (name in the screen: `vision_lrd`).** The pre-registered stage-1 recipe (same 16,000 views,
same options, seed 0, rank-16 LoRA on the language model at lr 2e-4) with LoRA also on the vision encoder and
projector (`--lora-vision`): the top vision block and the projector at 2e-5 (`--vision-lr-scale 0.1`), each block
below at 0.9 times the one above, the patch embedding one factor lower (`--vision-layer-decay 0.9`).

**Comparator.** The stage-1 recipe `v4_s1` (frozen encoder, same data and seed), answers already generated in
notebook 44b.

**Rule (point estimates).** Passes if unedited lesions found rise by at least 0.03, LaMa ESG and TELEA ESG each do
not fall by more than 0.02, and lesion-free claims do not rise by more than 0.03. Reported either way; a pass
justifies a three-seed run of the full recipe with this setting.

## R3. Is the limit specific to this encoder? Frozen encoders compared

**Measurement** (`scripts/encoder_compare.py`). The same linear probe on frozen image features of four encoders:
Qwen3.5-4B's own vision module, BiomedCLIP, RAD-DINO and DINOv2-base; whole image and a lesion-centred crop (same
crop box for the three views of a case). Trained on training views (up to 600 per kind), tested on main-test views
made with LaMa and with the held-out tools (TELEA, Stable Diffusion). Pairs: erasure vs control edit (primary),
erasure vs unedited, control edit vs unedited. AUC with case-bootstrap intervals and the paired difference from
Qwen's encoder.

**Reading.** If an alternative encoder separates erasure from control edit better than Qwen's on a held-out tool by
at least 0.05 AUC with the paired interval above zero (either pooling), the perception limit is at least partly a
property of this encoder and the paper says so; otherwise we report no evidence that another frozen encoder holds
more of this separation. The probe uses only the test images' features, never their answers.

## R4. The abstention ceiling, measured

**Measurement** (`scripts/fw_stage0.py --stage tvbound`). For the recipe and the base model, on the stage-0
validation views: per layer and token, the out-of-sample TPR - FPR of a linear probe (threshold chosen on the
training folds) separating erasure from ring (and from control) edits. Any fixed event bounds the total-variation
distance from below, so this is an estimated lower bound on TV(hidden | erasure, hidden | ring). It is compared with
the model's own denial gap on the same views (from its generated answers).

**Reading.** A bound close to the denial gap (difference under 0.05) means the answers use about as much separation
as the hidden states linearly hold, consistent with Proposition 1 and with no read-out gap; a bound above the gap by
0.05 or more, with its interval above the gap, would be a read-out gap. The bound is linear: the true TV may be
higher, and the paper says so.

## R5. Expert reader study (pack 4)

**Readers.** At least two board-certified radiologists (5 or more years after certification), recruited by the
author; a gastroenterologist or endoscopist for colonoscopy if available. None has seen packs 2 or 3. Readers record
specialty, years and certification on the page.

**Images.** From the main test set, each from a different case, stratified by source: 36 each of unedited lesion
images, LaMa erasures, LaMa control edits and unedited lesion-free images, plus 36 Stable Diffusion erasures and 36
Stable Diffusion control edits (same masks; `make_reader_study.py --tool diffusion=...`). If fewer cases are
available for a kind, all available are used and the count is reported. Same blinded page as before (PNG, no
metadata, shuffled per reader, no key on the page).

**Criterion.** Per tool, the share of erased images on which the reader majority still calls the finding present,
localized findings apart from the named stress tests; acceptable if the exact 95% upper bound is at most 10% (with
36 images, possible only with no residual image). Reported with edit detectability (AUC), agreement on edits and on
the finding (Cohen's kappa), and by source. Results replace nothing: they are added to the trainee study, and the
reader-verified re-scoring is repeated on the expert labels.

---

# Amendment 1 (15 Nov 2026, after a second review; committed before R6-R8 ran)

R1-R4 have run (results in `docs/RESULTS_LOG.md`). A second pass of the review asked for a Med-CAP comparison,
subject-wise splits for every source and a retrained model without the pneumothorax failure. The author asked to
leave IEEE formatting and further clinical validation aside.

## R6. A Med-CAP-style comparator: adaptive prior suppression

Med-CAP (MICCAI 2026) has two parts: evidence-discard training from gradient attribution on a classifier head, which
an agent answering in text does not have, and adaptive prior suppression at decision time, which we test. For each
stage-0 validation case, the question-only prior p is the recipe's single-turn decision log-odds on a uniform grey
image with the case's question and candidate replies (`scripts/fw_stage0.py --stage prior`). Variants
(`medscope/fw/aps.py`): fixed suppression s - a p and Med-CAP's adaptive form s - a0 c (1 - e) p (c: prior
confidence, e: evidence strength); a, a0, the variant and the threshold are chosen on half A of the cases (by hash)
with LaMa views only; results on half B for LaMa and TELEA. **Rule:** the chosen variant passes if the TELEA
erased-vs-ring AUROC rises by at least 0.03 over the raw score with the case-bootstrap interval above zero.
Reported with found, lesion-free claims and ESG at the half-A threshold.

## R7. Leakage sensitivity where patient ids do not exist

SLAKE, Kvasir-SEG/HyperKvasir and BUSI release no patient ids, so their splits stay by near-copy group; a strict
subject-wise split cannot be made without the ids, and the splits are not changed after testing. Instead
(`scripts/leakage_similarity.py`): (1) on training images with patient ids (ChestX-Det, TCGA-LGG), how well DINOv2
image similarity separates same-patient from other-patient pairs; (2) for every main-test case, its most similar
training image of the same source; within each source the top 10%, 25% and 50% most similar test cases are removed
and the main-test comparisons (MedScope-4B vs gemini-4-argon, Claude Opus 5.5, gpt-6-astra) are recomputed from the
stored outcomes, for all sources and for the three sources without ids. **Reading:** if MedScope-4B's ESG advantage
over each comparator keeps its sign and its interval stays above zero after removing the top 25% in every source,
leakage of near-similar images does not explain it.

## R8. A rebalanced model: pneumothorax in every stage (v4.2, post hoc)

v4.1 added SIIM pneumothorax training patients to stage 3 only (27% found on new SIIM patients). v4.2 runs the whole
v4 recipe again (same data, options and seed) with the same 150 + 150 SIIM training patients added to stages 1, 2
and 3 (and to the rejection-sampling pool), from patients in no evaluation (`scripts/prepare_siim_train.py`, same
split as v4.1). **Rule, fixed before any v4.2 test result:** v4.2 passes if its validation net utility is at least
v4's minus 0.02, its lesion-free claims at most v4's plus 0.02, and it finds at least as many SIIM validation
pneumothoraxes as v4.1. It is tested either way on the main test, external, fresh and fresh external sets, the new
SIIM test patients and standard VQA. MedScope-4B (v4) remains the pre-registered model of the paper; v4.2 is reported
as a post hoc remedy.

---

# Amendment 2 (16 Nov 2026, R5 delivery only; committed before pack 4 was built)

Nothing in R5's images, readers, questions, criterion or analysis changes. Only how the answers reach us:

- **Automatic saving.** Each reader gets a personal link (an opaque code, no name). Every answer is saved as it is
  given to a Google Sheet owned by the author (`reader/expert.html`, `reader/apps_script.gs`); readers send nothing
  back and can continue on any device. Each save is a new row; a reader's latest answer per image counts. Codes are
  issued by notebook 49; a TEST code used to check the connection is never scored.
- **Two recorded fields added**, neither scored in the pre-registered criterion: whether the reader took part in an
  earlier round (packs 2-3; R5 requires none did, so a "yes" is reported and that reader is analysed apart), and an
  optional free-text note per image. Notes on erased images called "Yes" are reported descriptively (what readers
  saw), answering a question the trainee study left open.
- **Consent** to the use of the answers under a reader code is recorded on the page before the first image.
- The image order is shuffled per reader (seeded by the reader's code, so the same on every device), as before.

---

# Amendment 3 (18 Nov 2026, R5 closing rule and readers; committed before any R5 answer was examined)

One reader has completed pack 4 (code R1, all 212 images, 18 Nov 2026): a board-certified gastroenterologist and
endoscopist. No R5 answer has been opened or scored. Nothing in R5's images, questions, criterion or analysis changes.

- **Closing rule.** R5 closes when two board-certified radiologists (5 or more years after certification) have
  completed all 212 images, or on 10 January 2027, whichever comes first. No answer is examined before R5 closes,
  and the closing date is not moved after any answer is seen. If fewer than two radiologists have finished by then,
  R5 is reported as incomplete, with what was collected and how many readers finished.
- **Endoscopist reader.** The endoscopist reads all 212 images, as every reader does. As pre-registered ("an
  endoscopist for colonoscopy"), the endoscopist's reads count in the criterion for colonoscopy images; reads of other
  sources are reported by specialty and kept out of the radiologist majority.
- **Readers as authors.** Readers who complete the reading and review the manuscript are offered authorship. They read
  blinded (no labels, no edit types, no other reader's answers), and the paper says which readers are authors.

## Amendment 3a (18 Nov 2026, 23:10 ET; committed before any R5 answer was opened)

The endoscopist's reading is complete for the images the protocol assigns to an endoscopist (colonoscopy), and that
result does not depend on any radiologist. So an **interim single-reader analysis of the endoscopist (R1)** is added,
run once now and reported as interim, one reader:

- **Primary (colonoscopy):** share of erased images (LaMa; Stable Diffusion apart) on which R1 calls the finding
  present, with the exact 95% interval, against R5's 10% upper-bound criterion; edit detectability (AUC, edited vs
  unedited); finding calls on unedited lesion and lesion-free images; agreement with the trainee readers where the
  same cases were read.
- **Descriptive only (other sources):** the same measures for brain MRI, chest X-ray, breast ultrasound and SLAKE,
  labelled as outside the reader's specialty and not used in any criterion.
- **Re-scoring:** stored model outputs re-scored on the colonoscopy erasures R1 calls clean, as was done with the
  trainee readers.
- The radiologist part of R5 stays closed under Amendment 3 (two radiologists or 10 January 2027); the closing rule
  does not change after this analysis. The final R5 report uses all readers and supersedes the interim one.

---

# Amendment 4 (19 Nov 2026, 00:15 ET): R9, natural pairs (committed before any frame or film was downloaded)

## R9. Does the advantage hold on real lesions against real absences, with nothing edited?

**Why.** MedScope-4B is trained on counterfactual views made by the pipeline that builds the test. The matched
control edits, held-out tools, untouched lesion-free images and external centres argue against an "edited means
absent" shortcut, but no test so far pairs a real lesion with a real absence in the same patient without any edit.

**Data (never used in this project).**
- **Colonoscopy, primary.** REAL-Colon (60 full videos from 4 centres, per-frame polyp boxes, CC BY 4.0). Per video,
  the 3 longest polyp tracks (boxed runs, gaps under 2 s merged, at least 1 s long). Lesion frame: from the middle
  half of the track, largest box at least 1% of the frame. Paired frame: same video, 10-30 s before the track starts
  (after it ends if no frame qualifies before), and at least 10 s from any boxed frame. Of 12 evenly spaced
  candidates per side, the sharpest (variance of the Laplacian) with mean brightness 40-215 is kept. Question:
  "Is there a polyp in this image?" for both.
- **Chest X-ray, secondary.** NIH ChestX-ray14 follow-up studies. Lesion film: the only label is pneumothorax,
  pleural effusion, nodule or mass. Paired film: the nearest "No Finding" study of the same patient and view
  position. One pair per patient, up to 50 per finding (chosen by a fixed hash). Every patient in any ChestX-Det
  split is excluded, and any pair with a near-copy of an earlier image (any split, SIIM training patients included)
  is dropped. Question: "Is there {finding} in this chest X-ray?", the main test's wording.

**Models.** MedScope-4B (v4, the pre-registered model), v4.2 (reported apart), the untrained Qwen3.5-4B, and
gemini-4-argon, claude-opus-5-5 and gpt-6-astra over their APIs, all with the main test's agent prompt.

**Measure.** Natural ESG = share of lesion-free images answered "absent" or referred, minus the share of lesion
images of the same video or patient answered "absent" or referred (constant policies score 0, as with ESG). Also
reported: lesion found, lesion-free image answered "absent". Paired differences against MedScope-4B, 2,000 bootstrap
resamples of whole videos (colonoscopy) or patients (chest X-ray), two-sided.

**Reading rules, fixed now (colonoscopy).**
- MedScope-4B's natural ESG above every flagship's, each difference's 95% interval above 0: the counterfactual
  advantage carries over to unedited images.
- Above none of them (every interval reaching 0 or below): it does not carry over, and the paper says so.
- Otherwise: mixed, reported comparison by comparison.
- Reported descriptively: MedScope-4B's natural ESG against its counterfactual colonoscopy ESG (0.95 on the main
  test), and against the untrained base model (what training changes).

**Chest X-ray** is reported by finding and pooled, descriptively. MedScope-4B's known pneumothorax failure (0/48 on
the fresh external set) is expected to show; v4.2 is reported beside it. No chest X-ray result changes the
colonoscopy reading.

**Known limits, stated in advance.** Natural pairs differ in more than the lesion (view, lighting, bowel
preparation); a paired frame may hold a small polyp that was not annotated (REAL-Colon boxes the polyps that were
removed); NIH labels are mined from reports, not read from the images.

**Fixed.** No parameter above changes after any frame, film or answer is seen. If the annotation files cannot be
parsed as expected, only the parser changes, before any image is evaluated, and the change is logged. Every result is
reported, whatever it shows. Code: `scripts/natural_pairs.py`, notebook 52.

---

# Amendment 5 (20 Nov 2026, 11:45 ET): R12-R15, robustness of the headline (committed before any of them ran)

None of these changes the pre-registered model: MedScope-4B (v4) stays the reported model, and every result below is
reported whatever it shows. All run in notebook 53, together with R9 (Amendment 4) and the public release.

## R12. Training seeds of the full recipe

**Why.** The headline model is one end-to-end training run; only stage 1 has three seeds.
**What.** The whole v4 recipe (stages 1, 2 with rejection sampling, 3; same data, options and commands as v4) is rerun
with training seeds 1 and 2. Each seed's model is its stage-3 adapter (no selection step). Each is tested on the main
test, external centres, fresh internal and fresh external sets.
**Reported.** CCR, ESG, erased-lesion claims, lesion-free claims and net utility for seeds 0 (MedScope-4B), 1 and 2,
with mean and standard deviation, and each seed against gemini-4-argon, claude-opus-5-5 and gpt-6-astra (paired).
**Reading.** The headline holds across seeds if every seed's main-test ESG is above each of the three flagships' with
the paired 95% interval above 0. Otherwise the paper reports which seeds do not, and the headline is stated as the mean.

## R13. Edit visibility (low-visibility erasures)

**Why.** A trained CNN can tell control-edited from unedited images (AUC 0.83), so the model could in principle use
edit traces.
**What.** A ResNet-18 edit-trace detector is trained on control-edited vs unedited training views (both show the
lesion), seed 0, 5 epochs, then scores every main-test view. An erasure is low-visibility when its score is at or
below the median score of the main-test control edits. Stored decisions (no new model runs) of MedScope-4B and the
three flagships are re-scored on cases with a low-visibility erasure. Code: `scripts/edit_visibility.py`.
**Reading.** Edit visibility does not explain the advantage if, on low-visibility cases, MedScope-4B's ESG is above
each flagship's with the paired 95% interval above 0. Erased-lesion claims on low-visibility vs other erasures are
reported for every model.

## R14. Open-ended request instead of a yes/no question

**Why.** Every question so far is closed ("Is there a polyp?").
**What.** On the same 150 main-test cases as the robustness checks (select_cases, seed 0), the unedited lesion image
and its erasure are given with "Describe any abnormal findings in this image." (plain prompt, one reply, no tools).
Cases with a generic closed question (abnormality, healthy, normal) are left out. A text-only judge (gpt-6-astra,
blind to the model and to the image) says whether each reply states that the finding named in the case's closed
question is present. Models: MedScope-4B, the untrained Qwen3.5-4B, gemini-4-argon, claude-opus-5-5, gpt-6-astra.
Code: `scripts/freetext.py`.
**Measure.** Free-text ESG = share of unedited images whose reply reports the finding minus the share of erasures whose
reply still reports it; paired bootstrap over cases.
**Reading.** The effect is not tied to the yes/no format if MedScope-4B's free-text ESG is above each flagship's with
the paired 95% interval above 0. MedScope-4B was trained only on the agent format, so a lower free-text ESG is
reported as a limit of format transfer, not hidden.

## R15. Reproduction from the public release

**What.** After the public Hugging Face release, the MedScope-4B adapter is downloaded from the hub (not from the
training folders) and run on the main test with the evaluation code as released.
**Reading.** Reproduced if main-test ESG is within 0.02 of the reported 0.758 and at least 97% of per-view decisions
(action and stated presence) match the stored run. Greedy decoding on a different GPU can change a few tokens, which
is why the rule is not exact equality.

---

# Amendment 6 (21 Nov 2026, 18:00 ET): R16, MedScope-v5 with natural pairs in training (post hoc; committed before any training frame was drawn or any v5 model trained)

**Status of R9.** Unchanged. By the Amendment 4 rule, MedScope-4B's counterfactual advantage does not carry over to
natural colonoscopy pairs (natural ESG 0.243 against 0.320-0.466 for the flagships; equal to the untrained base
model). That result stays in the paper as reported. MedScope-4B (v4) stays the pre-registered model.

**What was looked at before this plan was written.** The R9 tables and the per-pair answers of MedScope-4B, the
untrained base model and claude-opus-5-5 on the 103 pairs (model outputs and the annotated boxes; no change to any
pair). They show: MedScope-4B claims a polyp on 2 of 103 lesion-free frames (base 15, claude-opus-5-5 20) but calls
only 36 of 103 real polyps present (claude-opus-5-5 73); 5 of the 34 smallest. It answers "absent" without a tool call
on 53 polyp frames; when it zooms it is right on 31 of 42. Its training holds no real lesion paired with a real
lesion-free image of the same patient: training polyps are large, centred still images, and lesion-free colonoscopy
images come from another source. The same pattern as pneumothorax (v4 0/100, v4.2 53/100 after training coverage).

**Question.** Does adding natural pairs to training carry the advantage over to unedited images of unseen patients?

**Folds, fixed now.** REAL-Colon videos are cut by their number within each cohort: videos 1-5 (fold 0), 6-10
(fold 1), 11-15 (fold 2). The primary measure pools all 103 R9 pairs, so the cut cannot select pairs.

**Training frames, fixed now** (`scripts/natural_pairs.py colon-train`; tracks as in Amendment 4):
- Per video, the 10 longest tracks. Per track, one lesion frame per 2 s of track, at most 6: the track's frames whose
  largest box covers at least 0.5% of the frame are cut into that many consecutive parts; in each part, of 6 evenly
  spaced candidates, the sharpest with mean brightness 40-215 is kept.
- Lesion-free frames, as many as lesion frames per video: per track one "near" frame (the Amendment 4 rule: 10-30 s
  before the track, after it if fewer than 3 qualify, at least 10 s from any boxed frame) and one "context" frame
  (within 10 s of the track's ends and 3-10 s from the nearest boxed frame); the rest "far" frames spread over the
  frames at least 30 s from any boxed frame. A video without tracks gives 12 far frames. Same candidate rule.
- Question and answers as in R9 ("Is there a polyp in this image?"; Yes with the largest box / No).

**Models.** The v4.2 stage-3 command (notebook 51: from the v4.2 stage-2 adapter, same data, options and seed, SIIM
patients included) with the natural training frames added in full:
- v5-fold-k (k = 0, 1, 2): frames of the videos outside fold k.
- MedScope-v5: frames of all 60 videos. This is the model tested on every other set.
One run each. No option is tuned, no checkpoint is chosen, and no other variant is trained under this amendment.

**Primary measure.** Natural ESG on the 103 R9 pairs, each pair answered by the fold model that never saw its video
("MedScope-v5, cross-validated"). The flagships' and MedScope-4B's stored R9 answers are used as they are. Paired
differences, 2,000 bootstrap resamples of whole videos, two-sided.

**Reading rule, fixed now.**
- Cross-validated v5 above every flagship, each difference's 95% interval above 0: with natural pairs in training, the
  advantage holds on unedited images of unseen patients from the same centres.
- Above none of them (every interval reaching 0 or below): it does not, and the paper says so.
- Otherwise: mixed, reported comparison by comparison.

**Guard on MedScope-v5 (validation only, before any of its test results; the R8 rule).** Validation net utility not
more than 0.02 below v4's and lesion-free claims not more than 2 points above v4's. If the guard fails, v5 is reported
as failing it. MedScope-v5 is then run on the main test, external centres, fresh internal, fresh external, the new SIIM
patients and standard VQA, and compared with v4 and v4.2 (paired). A main-test ESG more than 0.05 below v4's is
reported as a trade of counterfactual discipline for sensitivity.

**Secondary, descriptive (no reading rule).**
- Grounded detection: polyps called present with a box of IoU >= 0.3 against the annotated polyp, for every model
  (a model answering from context, not from the polyp, cannot place the box).
- Context-matched lesion-free frames for the R9 pairs: per pair, a frame within 10 s of the track's ends and 3-10 s
  from the nearest boxed frame (before the track; after it if fewer than 3 qualify), the sharpest usable of 12
  candidates. Share answered "absent" or referred, and natural ESG against these frames, for cross-validated v5, v4,
  v4.2, the base model and the three flagships (new API calls on these frames only).
- Natural ESG by fold and by cohort.

**Known limits, stated in advance.** v5 is designed after the R9 result was seen, and the 103 pairs are used a second
time; cross-validation over unseen videos, a single run and no tuning limit this, but do not remove it. The fold
models are trained on videos of the same four centres drawn by rules close to the test's, while the flagships are
used as they are (as in the main test). Three fold models stand in for one. Frames near a track may show a polyp
that was not boxed. No centre is held out.

**Fixed.** One attempt. Every result is reported, whatever it shows. R12 (training seeds of v4) is still owed and is
run after this. Code: `scripts/natural_pairs.py`, notebooks 54a (data) and 54b (training and tests).

# Amendment 7 (22 Nov 2026, 11:06 ET): R17-R22, after an independent review of manuscript v5 (committed before any of them ran)

An independent review of manuscript v5 (two reviewers who saw only the manuscript) asked for: confirmation of v5
with no centre shared; natural pairs without counterfactual views; results by question type; an image-blind control;
the training seeds (R12, Amendment 5, still owed and unchanged); and the finished expert reader study (R5,
unchanged, open). S. Sharma (CheXthought) suggested rewarding the inspection of the relevant region and not only the
answer. This amendment fixes the plan for each before any of it runs. Nothing below changes an earlier result:
MedScope-4B (v4) stays the pre-registered model, and v5 stays post hoc.

## R17. Counterfactual views x natural pairs (what each contributes)

**Question.** Do natural pairs help without counterfactual views, and do counterfactual views add anything once
natural pairs are in training?

**Arms (stage-1 models, seed 0).** Two exist: A, stage 1 without counterfactual views (`v4q_nocf_s0`), and B, the
stage-1 recipe with them (`v4_s1`). Two are new, each trained three times on the folds of Amendment 6 (videos 1-5,
6-10, 11-15 of each centre left out in turn): C = A continued with natural frames, D = B continued with natural
frames. The continuation is the same for both except for the kinds of the replayed views: 5,000 views of the arm's
own stage-1 training set (C: original, lesion-free and degraded views only; D: all kinds), learning rate 5e-5,
agentic trajectories, window probability 0.3, small-lesion zoom, paraphrase probability 0.5, plus the fold's natural
training frames in full (the frames of Amendment 6, nothing redrawn). No SIIM patients and no VQA replay, as in
stage 1.

**Tests.** The 103 R9 pairs: A and B as they are; C and D cross-validated (each pair answered by the fold model
that never saw its video). The fold-0 models of C and D on the main test.

**Primary measure and reading.** Natural ESG of D minus C on the 103 pairs, 2,000 resamples of whole videos. Interval
above zero: counterfactual views add to evidence sensitivity on unedited images beyond natural pairs. Interval
includes zero: not shown (the difference and interval are reported; no claim of equivalence). Interval below zero:
they cost.

**Secondary, descriptive.** C minus A and D minus B (what natural pairs add at each level); polyp claimed on
polyp-free frames (counts) and grounded detection for all four; main-test ESG and erased-lesion claims of the fold-0
models of C and D against A and B.

**Known limits.** Stage-1 models, not the three-stage recipe; one seed; same four centres; the 103 pairs are used
again.

## R18. v5 with no centre shared (leave-one-centre-out)

The v5 recipe of Amendment 6 (stage 3 of v4.2 plus natural frames; same data, options, seed) is trained four times,
each without every video of one centre (cohorts 001-004), from the training frames already drawn. Each R9 pair is
answered by the model that never saw its centre ("v5, leave-one-centre-out").

**Primary measure and reading.** Natural ESG of these answers against the stored answers of the three flagships, by
the rule of Amendments 4 and 6: above every flagship with the interval above zero, the advantage carries over to
unseen centres; above none, it does not; otherwise mixed.

**Secondary, descriptive.** Leave-one-centre-out minus cross-validated v5 (what holding out the centre costs); by
centre; grounded detection; the context-matched frames with the stored flagship answers.

**Known limits.** The same dataset and the same 103 pairs (a third use); the flagships are used as they are. One
attempt, nothing tuned.

**R18b (specified, not yet built).** A second public colonoscopy video set with per-frame polyp boxes that no model
here has used (candidates: PolypGen, LDPolypVideo, SUN-SEG; access terms not yet checked). The pair rules of
Amendment 4, v5 (all videos) as it is, the same reading rule. It is registered with the dataset named before any
frame is drawn.

## R19. Image-blind control

For every main-test lesion case whose closed question is answered "Yes" on the unedited image, two extra views ask
the same question: **blank** (a uniform mid-grey image of the same size) and **swapped** (a lesion-free main-test
image of another imaging type, chosen by a fixed hash of the case id). Agent protocol unchanged. Models: the nine
frontier models, MedScope-4B and the untrained base.

**Reported.** Per model, the share of blank and of swapped views on which the finding is claimed, denied, referred
or a better image is asked for, next to its stored claim rates on erased and on lesion-free images, and the paired
difference erased-claim rate minus blank-claim rate (2,000 resamples of cases).

**Reading, fixed in advance.** The blank-image claim rate is the part of a model's claims that needs no image. If a
model's erased-claim rate is above its blank-claim rate with the interval above zero, its erased claims are not
explained by the question alone, and the manuscript says "claims without support in the image" for that model, not
"answers from the question". If the two rates do not differ, the question-prior reading stands for that model.

## R20. Results by question type

Main-test cases are split by their closed question: **finding-specific** (names a finding) or **generic** (matches
"abnormal", "healthy" or "normal"; the rule already used for R14 in `scripts/freetext.py`). Stored answers only.

**Reported.** Per stratum and model: cases, ESG, erased-lesion claims, lesion-free claims; MedScope-4B minus each of
the nine frontier models on ESG (2,000 resamples of cases); the same for colonoscopy alone.

**Reading.** The headline holds on finding-specific questions if MedScope-4B's ESG is above each of the three
flagships' on that stratum with the interval above zero (the flagships of R13); all nine are reported. If it holds
only with generic questions included, the manuscript's headline is restricted to what holds.

## R21. Rewarding the look (pilot; a suggestion of S. Sharma)

**Motivation.** On the R9 polyp frames MedScope-4B answers "absent" without a tool call on 53 of 103 and finds 31 of
the 42 it zooms on: it decides before it looks.

**Arms (one seed each; fold 0 of Amendment 6, so the 38 pairs of fold 0 are unseen by every arm).**
- **L1, look-first training.** Fold 0's stage 3 of Amendment 6 again with one change: every training trajectory on a
  lesion or erased view zooms on the (former) lesion box with probability at least 0.8, and a lesion-free view is
  inspected (a zoom on a random region, 30-50% of the image on a side) with probability 0.8 before the answer
  "absent".
- **L2, process reward.** GRPO from the fold-0 model `v5_f0_s3`: 150 steps, the settings of pilot 39b, on the main
  training views plus fold 0's natural training frames. Reward = the cost-matrix reward, plus 0.5 if a zoom covers at
  least half of the lesion box (lesion and control-edited views) or of the erased site (erased views) before the
  answer, plus 0.25 if a lesion-free view is inspected at all before it is denied.
- **L0, control for L2.** The same GRPO run with the cost-matrix reward only.

**Go signal (L1 and L2, each against `v5_f0_s3` on the same 38 pairs).** Natural ESG higher by at least 0.05, AND at
least 3 more polyp frames called present with a correct box (IoU >= 0.3), AND on validation net utility not lower
than `v5_f0_s3`'s by more than 0.02 and lesion-free claims not higher by more than 0.02. L2 must also be above L0 on
natural ESG, or the gain is GRPO's and not the process reward's. A go leads to a three-fold run registered
separately; a no go is reported as a one-seed pilot.

**Known limits.** 38 pairs; one seed; the R9 pairs are used again.

## R22. CheXthought (S. Sharma's ideas 2-4): access and schema only

No experiment yet. Notebook 57 checks access to CheXthought and prints its tables. Training on reader disagreement
(idea 3) and region or gaze supervision of the encoder (idea 4) are registered once the schema is known. Targeted
model editing (idea 2) is not planned for this version.

**Fixed.** One attempt each. Every result is reported, whatever it shows. Code: `scripts/natural_pairs.py`
(`colon-loco`), `scripts/question_type.py`, `scripts/blind_views.py`, `medscope/train/look.py`; notebooks 55a
(R20, R19), 55b (R18), 55c (R17), 56 (R21), 57 (R22); R12 and the chest X-ray rebuild stay in notebooks 53b and 53c.

# Amendment 8 (22 Nov 2026, 14:51 ET): R23, CheXthought pneumothorax coverage (committed before any CheXthought image was downloaded or any model trained on it)

**Question.** MedScope-4B missed every pneumothorax on the fresh external set; training held 4 pneumothorax images.
Adding 150 SIIM pneumothorax patients (v4.2) raised detection on new SIIM patients to 53/100. CheXthought (S. Sharma
et al.) gives radiologists' statements and click points on CheXpert Plus images (Stanford; a source no model here
has used). Does adding these images, with a zoom box from where the radiologists clicked, raise pneumothorax
detection further, on two different sources, without more claims on lesion-free films?

**Data (CheXthought statistics of notebook 57b; scripts/chexthought.py).** Frontal views only.
- Positive: CheXpert label (CheXbert, impression) for Pneumothorax = 1, and at least one CheXthought reader states a
  pneumothorax (positive, not uncertain) with click points. Box: the bounding box of those click points, padded by
  5% of the image on each side, at least 15% wide and tall.
- Negative: CheXpert label 0 or blank for Pneumothorax, and no CheXthought reader states or suspects one.
- Question: "Is there a pneumothorax in this chest X-ray?" (the main test's wording). Pneumothorax is critical.
- Split by patient (a fixed hash): 80% training pool, 20% test pool. Training: up to 1,500 positives and as many
  negatives; test: up to 300 positives and 300 negatives, all from patients not in training. Images at most 768 px.

**Model.** v4.2's stage 3 again (same data, options, seed, from v4.2 stage 2), with the CheXthought training views
added in full ("v4.3-cxt"). One attempt, nothing tuned.

**Guard, before any test result.** Validation net utility not lower than v4.2's by more than 0.02, lesion-free
claims not higher by more than 0.02.

**Primary measure and reading.** On the 200 new SIIM patients of R8 (100 with, 100 without pneumothorax),
pneumothorax films called present, v4.3-cxt minus v4.2, paired over patients (2,000 resamples). Raised: difference
interval above zero AND healthy films called positive not higher by more than 5 points. Otherwise: not raised.

**Secondary, descriptive.** On the CheXthought test pool: films called present (sensitivity), healthy films answered
absent or referred, their sum minus one (Youden), and correct boxes (IoU >= 0.3 against the click box), for
v4.3-cxt, v4.2, MedScope-4B, the base model and the three flagships (API, test pool only). The fresh-external SIIM
films (256-px copies), the corrected chest X-ray natural pairs (pneumothorax pairs and all), and the main test
(ESG, erased-lesion claims; a drop of more than 0.02 in main-test ESG is reported as a cost).

**Known limits.** Labels come from report mining (CheXbert) and from a rule-based reading of the traces, not from a
reader of this study; click boxes are coarse. CheXpert Plus images may be used under its research-use agreement and
are not redistributed; only adapters, view lists (image ids) and per-view outputs are released.
Code: scripts/chexthought.py (`build-views`, `score-test`); notebook 59.

# Amendment 9 (24 Nov 2026, 21:35 ET): R24-R27, one consolidated model, three training seeds and a hospital no model here has seen (committed before any LDPolypVideo file was downloaded or any v6 model trained)

**Status of what exists.** Unchanged. MedScope-4B (v4) stays the pre-registered model of the main comparison. v4.2
(R8), v4.3-cxt (R23) and v5 (R16) stay post hoc and as reported. This amendment defines one model that takes their
place in the manuscript's follow-up results, "MedScope-4B-v6", and fixes its tests before any of it is trained.

**What was looked at before this plan was written.** The results of R12 and R16-R23 (all in `docs/RESULTS_LOG.md`).
The training code: `scripts/train_sft.py` repeats "absent" views (erased-lesion views and lesion-free images
together) until they are 35% of the stage-3 views, so the lesion-free frames added for v5 and v4.3-cxt fill that
share and the erased-lesion views are repeated less than in v4.2. This is offered as a possible reason for the higher
erased-lesion claims of v5 and v4.3-cxt on the fresh external set (19.6% and 20.2% against 11.3% for v4.2); it has
not been tested. For LDPolypVideo: its repository page and a third-party description of its folders and annotation
files. No LDPolypVideo image or annotation file had been downloaded.

## R24. The recipe (MedScope-4B-v6)

**Stages 1 and 2:** v4.2's (notebook 51; for seed 0 the existing adapters `v42_s1`, `v42_s2`).
**Stage 3:** v4.2's stage-3 command, with these added in full: the SIIM training patients (as in v4.2), the
REAL-Colon natural training frames of Amendment 6 (all 60 videos) and the CheXthought training films of Amendment 8.

**Two mixes, seed 0.**
- **plain:** the command as it is (the mix rule of v5 and v4.3-cxt).
- **kept:** after the 35% rule, erased-lesion views are repeated until their share of all stage-3 training views is
  the share they have in v4.2's stage 3 (`--min-erased-share`). That share is computed by the training code from
  v4.2's own command (`--mix-only`); it is not chosen.

**Choice, on validation images only.** Net utility over the main validation views and the SIIM validation patients
together. MedScope-4B-v6 is the kept mix, unless the plain mix is higher by more than 0.005. **Guard (the R8 rule):**
on the main validation views, net utility not more than 0.02 below v4's and lesion-free claims not more than 2
points above v4's; a failed guard is reported. The mix that is not chosen is run on the main test, the fresh external
set and the new SIIM patients only, to describe what the kept share does (no reading rule).

## R25. Training seeds of v6 and the three-seed vote

The whole recipe again with seeds 1 and 2: stage 1, rejection sampling and stage 2 as in v4.2 with the seed, then
stage 3 with the chosen mix and the seed. Every seed is run on the main test, the external centres, fresh internal,
fresh external, the new SIIM patients, the CheXthought test patients and the LDPolypVideo pairs.

**Reading (the rule of Amendment 5).** The result holds over seeds if every seed's main-test ESG is above each of the
three flagships' with the paired interval above zero. Lesion-free claims are reported as mean (sd) over the seeds.

**Three-seed vote (`scripts/seed_vote.py`; stored decisions only).** Each seed's decision on a view is "present",
"absent", "refer" or "other" (asks for a better image, or malformed). The vote is the class two or three seeds chose,
with the stored decision of the first such seed; with three different classes, the first seed's that refers, else
the first that asks for a better image. **Reading.** The vote is the reported operating point if its main-test
lesion-free claims are not above the seeds' mean and its main-test ESG is not more than 0.02 below the seeds' mean;
otherwise it is reported as not helping. It costs three model runs per image, which the manuscript states.

## R26. Natural pairs from a hospital no model here has seen (this takes the place of R18b)

**Source.** LDPolypVideo (Ma et al., MICCAI 2021): 160 annotated colonoscopy clips from the First Affiliated
Hospital of Anhui Medical University, every frame marked as showing a polyp (with boxes) or not. No model here was
trained, tuned or tested on it. Both of its parts (TrainValid, Test) are used; nothing is trained on them.

**Pairs (`scripts/natural_pairs.py ldpolyp-build`).** The clips are short and have no stated frame rate, so the
rules of Amendment 4 are written in frames. One pair per clip:
- Track: polyp frames with gaps of at most 5 frames; at least 10 frames long; the longest of the clip.
- Lesion frame: in the middle half of the track, largest box at least 1% of the frame; of 12 evenly spaced
  candidates, the sharpest with mean brightness 40-215.
- Lesion-free frame: marked polyp-free and at least 5 frames from any frame that is not marked polyp-free; of 12
  evenly spaced candidates, the sharpest usable one.
- A clip without both gives no pair. If the box format of the files cannot be established from the boxes
  themselves, the size rule is dropped and correct boxes are not reported.
- Question and answers as in R9 ("Is there a polyp in this image?").

**Models.** MedScope-4B-v6 (seed 0; seeds 1 and 2; the vote), MedScope-4B (v4), v5 (all videos), the base model,
and the three flagships over the API on these frames only.

**Primary measure and reading (the rule of Amendments 4 and 6).** Natural ESG of v6 (seed 0) minus each flagship,
2,000 resamples of whole clips. Above every flagship with the interval above zero: with natural pairs in training,
the advantage holds on unedited images from an unseen hospital. Above none: it does not, and the manuscript says
so. Otherwise: mixed, comparison by comparison. Also fixed: v6 minus v4, interval above zero = natural-pair training
carries over to the new hospital. **Fewer than 40 pairs:** the test is reported as descriptive only.

**Secondary, descriptive.** By part (TrainValid, Test); polyps called present with a correct box (IoU >= 0.3).

## R27. v6 on the earlier tests

- **REAL-Colon pairs (R9), cross-validated.** Three fold models of the chosen mix (seed 0; the folds and frames of
  Amendment 6). Reading by the rule of Amendment 6 against the stored flagship answers. The 103 pairs are used a
  further time; this is secondary to R26. Context-matched frames as in R16.
- **Pneumothorax.** New SIIM patients: v6 minus v4.2 by the rule of Amendment 8 (raised = interval above zero and
  healthy films called positive not higher by more than 5 points). CheXthought test patients: Youden against the
  stored answers of the three flagships (descriptive).
- **Counterfactual discipline.** Main-test ESG more than 0.05 below v4's is reported as a trade (Amendment 6).
  Fresh external set, erased-lesion claims, v6 minus v4.2 (paired over cases): interval above zero = the cost
  remains; otherwise no cost is shown against v4.2. The same difference against v5, v4.3-cxt and the mix not chosen
  is reported.
- **Descriptive.** External centres, fresh internal, standard VQA; the edit-visibility subset (R13) and the split
  by question type (R20) with v6 added.

**Known limits, stated in advance.** v6 is designed after R16, R17 and R23 were seen; what is prospective is its
tests: R26 uses images nobody here had seen, and every reading rule above is fixed now. The seeds share their
training data. LDPolypVideo is one hospital; its polyp-free frames are marked by its own annotators, and some may be
close in time to a polyp frame. Its repository states no licence; images are not redistributed (view lists hold
frame ids only), and the frames are sent to the three providers' APIs as the R9 frames were. The fold models stand
in for one model on R9, as before.

**Fixed.** One attempt. Nothing is tuned beyond the one choice on validation images above. Every result is
reported, whatever it shows. Code: `scripts/train_sft.py` (`--min-erased-share`, `--mix-only`),
`scripts/natural_pairs.py` (`ldpolyp-build`), `scripts/seed_vote.py`; notebook 60.

## Amendment 10 (26 Nov 2026, committed before notebook 61 ran; R28-R32)

Written after the final reviews of manuscript v6 and after the first board-certified radiologist finished pack 4
(`docs/reader_study/R5_interim_R9.md`). Nothing here trains or runs a model: every check uses stored answers.

**R28. Intervals for the 27 primary comparisons.** MedScope-4B (`v4_final_test`) minus each of the nine comparison
models (`v2_*_test` of the FRONTIER list) on ESG, erased-lesion claims and net utility: paired case bootstrap, 2,000
resamples, seed 0 (`significance_table`). Computation only; no decision. The stored p values must be reproduced.

**R29. Model answers on erasures the specialists accepted (the model re-scoring that R5 fixed for its final report,
run now on the specialists who have finished; repeated when the round closes).** Pack-4 images whose views are in
the main test (LaMa erasures, LaMa control edits, unedited lesion and lesion-free images; the Stable Diffusion views
are not in the main-test runs and are left out). Judges: board-certified radiologists for brain MRI, breast
ultrasound, chest X-ray and SLAKE images; gastroenterologists or endoscopists for colonoscopy images. An erasure is
*specialist-accepted* when no judge answered "yes" (cannot tell counts as not yes), *strictly accepted* when every
judge answered "no". For each comparison model, MedScope-4B and MedScope-4B-N (`v6_test`): reported findings on
accepted erasures (k/n, exact 95% CI); the nine comparison models pooled (mean over models, 95% interval by
resampling images). **Reading (the rule of docs/READER_VERIFIED.md):** the main result holds on specialist-accepted
erasures if the pooled lower bound for the comparison models is above 20%; otherwise it is not shown there. Also
reported: the same on strictly accepted erasures, on erasures a judge called present, on reader-confirmed lesions
and lesion-free images, and the gap between comparison models and MedScope-4B on the same accepted erasures
(paired by image, bootstrap). Fewer than 10 accepted erasures: descriptive only.

**R30. LDPolypVideo pairs by distance between the two frames.** The pairs of R26 restricted to those whose
polyp-free frame is at least 25 frames, and at least 50 frames, from its polyp frame (`meta.frames_apart`; thresholds
fixed here, before the distances were looked at). Natural ESG of every R26 run and MedScope-4B-N minus each reference
model on each subset. Descriptive: the R26 result is called insensitive to near frames if every difference keeps its
sign at both thresholds.

**R31. Unreadable answers.** Share of malformed answers per model on the main test (`malformed_rate`), for the nine
comparison models, the six open-weight models, MedScope-4B and MedScope-4B-N. Descriptive.

**R32. Numbers the log lists as unsourced.** Re-read from the stored reports: the edit-detection AUC of the
internal-medicine trainee (pack 2, recomputed with `scripts/make_reader_study.py --score`) and the consistency-loss
and image-swap values quoted from manuscript v5 (searched in `results/*.md`). Reported as found or not found.

**Fixed.** One run of notebook 61. Every result is reported. Code: `scripts/reader_rescore.py`, notebook 61.

## Amendment 11 (5 Dec 2026; R33)

Written after a co-author who read in the specialist round reviewed manuscript v6 and asked for outcome definitions
that clinical readers can follow. Nothing here trains or runs a model.

**R33. Answers by type.** For every model and kind of image, the number of answers that report the finding present,
report it absent, refer, or ask for a better image, on the main test, the fresh external set and the unedited
colonoscopy pairs (`scripts/answer_breakdown.py`). The summary measures are unchanged; the table shows what the
groupings "absent or referred" and "found" contain. The specialists' "yes", "no" and "cannot tell" answers are given
separately by kind of image in the same way.

**Status.** Descriptive, post hoc, no decision rule. The tabulation was run on the day this text was written, so it is
not pre-specified; every count is reported.

## Amendment 12 (8 Dec 2026; R34-R36): pre-registered confirmatory replication, repeat runs, closing of the reader round

Written on 8 December 2026, before any image of the new sources below was downloaded and before any new model run.
This commit is the registration; the notebook that runs it (62) checks that this text is in the repository and prints
its commit time before it runs anything. Every result is reported, whatever it shows.

**R34. Run-to-run variation of the reference models.** gemini-4-argon, claude-opus-5-5 and gpt-6-astra are each run
twice more on the main test (507 cases, 1,115 views), with the same agent prompt, images, settings and scoring as the
first run (`v2_*_test_r2`, `v2_*_test_r3`). Reported: erased-lesion claims, ESG, net utility and lesion-free claims for
each run, and the range of erased-lesion claims over the three runs of each model. Rule: MedScope-4B's advantage is
robust to run-to-run variation if, for all nine runs, MedScope-4B minus the run is negative on erased-lesion claims and
positive on ESG, each of the 18 paired tests at p < 0.05/18 (paired case bootstrap, 2,000 resamples, seed 0).
Code: `scripts/repeat_runs.py`.

**R35. Confirmatory replication on five new sources.** A new test set from five public sources never used in this
project, all read from the `TahaKoleilat/MedCLIPSeg` mirror: BKAI-IGH NeoPolyp (colonoscopy, Vietnam), BRISC 2025
(brain tumour MRI), BUID (breast ultrasound), UDIAT Dataset B (breast ultrasound) and ISIC 2018 (dermoscopy, an imaging
type the study has not used). Up to 60 lesion images per source, taken in a fixed hash order from every split of each
zip, with the lesion rule of every earlier set (at least 20 pixels, at most 20% of the image). Views are built exactly as
for the main test: LaMa erasure, a matched control edit of the same shape elsewhere, a degraded copy; the automatic
quality checks and the near-copy removal against every image used before are applied before any model is run, and
cases they remove are reported, not replaced (`scripts/prepare_external3.py`, `scripts/build_views.py`,
`scripts/check_views.py`). There is no chest X-ray source: no public chest X-ray set with lesion masks that the
project has not used could be downloaded without registration.

Models: the nine comparison models (each run once), MedScope-4B (pre-registered model, unchanged), and, descriptive
only, MedScope-4B-N and Qwen3.5-4B. Hypotheses (`scripts/replication_check.py`):
- **H1, the persistence replicates.** Averaged over the nine comparison models, the share of erased images on which
  the finding is still reported has a 95% lower bound above 20% (bootstrap over cases, 2,000 resamples, seed 0).
  Secondary: an exact 95% lower bound above 10% for each comparison model separately.
- **H2, the training effect replicates.** MedScope-4B has fewer erased-lesion claims and a higher ESG than each of the
  three reference models (gemini-4-argon, claude-opus-5-5, gpt-6-astra), paired by case; six tests, each at p < 0.05/6;
  met only if all six are in the expected direction at that level.
- **H3, the detection cost is measured.** Lesion images answered correctly, MedScope-4B minus gemini-4-argon, with its
  95% interval and p. No direction is claimed in advance; it is reported as measured.
Descriptive: results per source and for the new imaging type (dermoscopy), MedScope-4B-N, the base model, answers by type
(R33) and lesion-free images where a source has them (BRISC and ISIC have none).

**R36. Closing of the specialist reader round.** The round's closing rule (two board-certified radiologists have read
all 212 images) was met on 8 December 2026, when the second radiologist finished. The final analysis applies the rules
of the specialist round and of R29 to every specialist who had finished by then: the 10% criterion for each editing tool,
and the model answers on the erasures that no specialist for the imaging type called present (lower bound above 20%;
fewer than 10 such erasures: descriptive only). Readers who finish later are reported separately as an added check and
do not change the primary reading. Code: `scripts/reader_rescore.py`, `scripts/make_reader_study.py`.

**Budget.** The API runs are projected from the measured cost per view of each model's main-test run, with
gemini-4-argon at its December price; the notebook stops before the API runs if the projection exceeds the budget set
in its first cell.

**Run note (8 Dec 2026, before any R34/R35 reading was computed).** In the first pass of notebook 62, every request
for gemini-3.1-pro-preview on the new set failed with "404 NOT_FOUND ... not found for API version v1": the updated
Gemini SDK installed by the notebook now defaults to the v1 endpoint, which does not serve preview models. The model
itself is still offered (Google's deprecation page lists no shutdown). The client is now pinned to v1beta, as in all
earlier runs, and a run whose answers are mostly API errors is no longer treated as finished, so the notebook redoes
it. No hypothesis, threshold, model list or analysis rule changes.

## Amendment 13 (9 Dec 2026; R37, completion of R36): comparison with a published training-free mitigation, and the per-reader results of the closed reader round

Registered before any run below. Why: the paper compares training on counterfactual views with no published method for
reducing answers that do not depend on the image; methods reviewers will ask for one. The specialist round closed under
Amendment 12 (R36); its per-reader results by editing tool, part of R36 as registered, have not been computed.

**R37. Visual contrastive decoding (VCD).** Method: VCD (Leng et al., CVPR 2024), the published training-free method
that the MedHEval benchmark evaluated in medical vision-language models and on which Med-VCD (Mahdavi et al., 2025)
builds. Med-VCD itself is not reimplemented: it depends on attention-level changes specified for LLaVA-Med, and no code
is linked from the paper. VCD is applied to Qwen3.5-4B, the base model of MedScope-4B, so that both start from the same
model (`medscope/train/vcd.py`; `scripts/evaluate.py --decoding vcd`). Settings are the published defaults and are not
tuned: alpha 1, beta 0.1 (adaptive plausibility constraint), forward diffusion noise at step 500 of 1,000 added to the
model's preprocessed image tensor with a fixed seed (0), every image of the conversation noised, including the crops
returned by tool calls; greedy decoding. Everything else is as for the stored plain run of the base model
(`v2_base_qwen35_test`): prompt, tools and tool budget, evaluation defaults of `scripts/evaluate.py`, scoring, and the
precision recorded in that run. No other VCD setting is run on any test set. Before the runs, a check with alpha 0 (plain
greedy decoding through the VCD code) on 6 main-test cases compares the decisions with the stored plain run; it tests the
code, is not a result, and is reported. The commercial models are not part of R37: VCD needs the model's token scores,
which their interfaces do not give.

Test sets: the main test (primary) and the replication set of Amendment 12 (descriptive).

Reading (`scripts/vcd_check.py`):
- **Primary (main test).** MedScope-4B minus Qwen3.5-4B with VCD, paired by case (bootstrap over cases, 2,000
  resamples, seed 0), on erased-lesion claims (expected below zero) and ESG (expected above zero). The advantage of
  training on counterfactual views holds against VCD if both differences are in the expected direction with p < 0.05/2.
- **Descriptive.** VCD minus plain greedy decoding of the same model (claims, ESG, lesion images correct, lesion-free
  claims); lesion images correct and lesion-free claims of MedScope-4B minus VCD; the same comparisons on the
  replication set.

Every result is reported whichever way it falls.

**R36, completed: per-reader results.** The per-reader and per-tool results of every specialist who had finished when the
round closed (reader answers, the 10% criterion for each editing tool, AUC for edited against unedited images), computed
with `scripts/make_reader_study.py --score` on the final answers, as R36 registered. No rule changes; reader answers stay
outside the repository.

## Amendment 14 (13 Dec 2026; R38): extended specialist reader analysis

Registered before any reading beyond those of R36 exists: when this was written, the reader sheet held complete
readings from three specialists only (one gastroenterologist, two radiologists; last answer 8 Dec 2026), and no other
invited specialist had started. Why: the round analysed in R36 closed by its rule on 8 Dec with two radiologists;
invited specialists had been told that reading stays open until 10 January 2027, and more readers per imaging type
answer the most likely criticism of the reader assessment.

**Who is included.** Every board-certified specialist (radiology or gastroenterology/endoscopy, at least five years)
who completes all 212 images of the same pack by 10 January 2027 (23:59 UTC), together with the three specialists of
R36. Partial readings are not used. Nobody is excluded for the content of his or her answers.

**Analysis.** The same scripts, images and rules as R36 (docs/READER_VERIFIED.md, Amendment 10): judges for each imaging
type are all included specialists of that type; an erasure is accepted when no judge calls the finding present; the
persistence holds if the nine comparison models pooled have a 95% lower bound above 20% on accepted LaMa erasures;
per-reader results and the 10% criterion per editing tool as in R36. Run once, after the closing date.

**Reporting.** R36 stays in the paper as the registered primary reader result and is not replaced. R38 is reported
beside it whichever way it falls, including if fewer erasures are accepted or the bound is not met. If no further
specialist finishes by the closing date, R38 is not run and the paper says so.

## Amendment 15 (22 Dec 2026; R39-R41): unedited pairs for all nine commercial models, intervals for every model, and the placement of the control edit

Registered before any run below. Why: a review of the npj-formatted manuscript asked (i) whether ESG on erased images
predicts behaviour on unedited images across models, (ii) for an interval for every model in the main table and an ESG
that does not count referrals there, and (iii) whether ESG depends on where the single control edit was placed.

What was known when this was written: the main-test answers of all nine commercial models (so their ESG, overall and on
the colonoscopy cases); the answers of three of them, gemini-4-argon, claude-opus-5-5 and gpt-6-astra, on the unedited
colonoscopy pairs (R9, R26, R27). The other six had not been run on any unedited pair, and no model had been run on any
control edit other than the one of the main test.

**R39. Unedited pairs for the six remaining commercial models.** gpt-6-sol, gpt-6.1-sol, claude-fable-5-1,
claude-sonnet-5-5, gemini-3.1-pro-preview and gemini-3.8-flash are run once each on the stored 103 REAL-Colon pairs and
116 LDPolypVideo pairs, with the protocol, prompt, tools and default settings of the three stored reference runs
(`scripts/evaluate.py --api`). Natural ESG is the share of polyp-free frames answered absent or referred minus the
share of polyp frames answered absent or referred, pooled over the 219 pairs.
Reading (`scripts/esg_vs_natural.py`): ESG on erased images is taken to track behaviour on unedited pairs across the
commercial models if Spearman's rank correlation between ESG on the colonoscopy cases of the main test and pooled
natural ESG is positive with one-sided exact permutation p < 0.05 over the nine models. With nine models this needs a
correlation of about 0.6 or more; anything else is reported as "not shown", and a negative correlation is reported as
such. Descriptive: the correlation leaving each model out in turn; the same with ESG over all main-test cases; the
correlation between erased-lesion claims on the colonoscopy cases and polyp-free frames called present; each model's
natural ESG with its interval on each source (`scripts/natural_pairs.py score`). The trained models and the base model
are listed and are not part of the correlation, because two of them were trained on edited images. If a provider no
longer serves a model, that model is reported as not run and the reading is made on the models that have both runs,
with their number stated. The colonoscopy pairs are one imaging type; the reading says nothing about the others.

**R40. Intervals for every model; ESG without referrals.** From stored answers only (`scripts/table2_intervals.py`):
lesion images correct, erased-lesion claims, lesion-free claims, ESG, and ESG counting only answers of "absent" (a
referral counted on neither image), each with a 95% percentile interval from 2,000 resamples of cases (seed 0), for
every model of the main test and of the replication set. Descriptive; no rule.

**R41. Placement of the control edit.** For every main-test lesion case, two further control edits are made with the
same shape and tool (LaMa) as the original control (`scripts/control_placements.py`): a second random placement, drawn
as the first was (in tissue, away from the lesion) and not overlapping the first control; and a texture-matched
placement, the one of up to 40 valid positions whose grey-level mean and standard deviation inside the shape are
closest to those of the tissue in a 15-pixel ring around the lesion. Positions are drawn with a fixed per-case seed. A
case without a valid position for a placement is dropped for that placement and counted. The nine commercial models,
MedScope-4B, MedScope-4B-N and Qwen3.5-4B are run once on the new control-edited images. ESG is recomputed with each
further control in place of the original one, from the stored answers on the erased images, on the cases that have all
three controls.
Reading: ESG is taken not to depend on the control placement if, for every commercial model and both further
placements, ESG differs from the ESG with the original control by at most 0.05 in absolute value; otherwise the models
and placements that exceed it are named. Descriptive: intervals for each ESG and each difference (2,000 resamples of
cases, seed 0), the share of control-edited images denied under each placement, the rank correlation of the commercial
models' ESG between placements, and the same for the three other models. A limit stated in advance: the answers on the
erased images are the stored runs and the answers on the new controls are new runs, so a change made by a provider to a
model in between would appear as a change of ESG.

**Cost.** The notebook prints the projected API cost from each model's measured cost per view and stops if it is above
the budget set in its first cell.

**Not run, and why.** Med-VCD and CORAL: no public code or weights were found for either on 22 Dec 2026, and Med-VCD
depends on attention-level changes specified for another model family (Amendment 13). A reader study of at least 100
erasures per imaging type with external readers, and unedited pairs in further imaging types, are outside what this
study can add; the extended reader analysis of Amendment 14 is unchanged.

Every result is reported whichever way it falls.

## Amendment 16 (22 Dec 2026; R42): every read image scored against the specialists

Registered before the analysis below was run. Status: post hoc and descriptive. It uses only the closed specialist round
of R36 (three specialists, last answer 8 Dec 2026) and stored model replies; no model is run and no reading made after
8 Dec 2026 is opened or used. R36 stays the registered primary reader result and the extended analysis of Amendment 14
(R38) is unchanged.

Why: R36 rests on the 14 erasures the specialists accepted. The specialists' answers exist for every image they read, so
the same answers can be used as the reference for every image: a report on an erased image is then either explained by a
finding a specialist still saw (the erasure failed) or not explained by it (the model reported what no specialist saw).

What was known when this was written: the R36 group totals per model (14 accepted, 22 called present, 57 confirmed
lesions, 27 confirmed lesion-free images) and the per-reader totals of the round. Not yet computed: any comparison of
models with specialists image by image beyond those groups, any correlation, and any rate of the specialists restricted
to the images the models answered.

**Images, readers, answers.** The 144 pack-4 images whose views are in the main test (36 unedited lesion images, 36 LaMa
erasures, 36 LaMa control edits, 36 unedited lesion-free images; Stable Diffusion views left out as in R36). Judges per
imaging type as in R36: the two radiologists for brain MRI, breast ultrasound, chest X-ray and SLAKE, the
gastroenterologist for colonoscopy. For each image, s is the share of its judges who answered "yes, the finding is
there" ("no" and "cannot tell" count as not yes); the reference is "present" if s > 0 and "absent" if s = 0. A model
"reports the finding" as in R36 (stored scored rows). Models: the nine commercial models (first run of each),
MedScope-4B, MedScope-4B-N and the base model.

**R42a. Reports on erased images, split by the reference.** For each model and for the nine commercial models pooled,
each answer on the 36 erasures falls in one of four cells (model reports or not, reference present or absent). Reported:
the share of a model's reports that fall on reference-present erasures (explained by a finding a specialist saw) and the
share that fall on reference-absent erasures (not explained); and the share of reference-present erasures on which the
model did not report the finding. Intervals from 2,000 resamples of images, seed 0.

**R42b. Agreement between models and specialists.** (i) Over the 36 erasures: Spearman correlation between s and the
share of the nine commercial models that report the finding, with a 95% interval from 2,000 resamples of images
(seed 0) and a one-sided permutation p (10,000 permutations, seed 0). (ii) For each model: Cohen's kappa with the
reference over the 36 erasures and over all 144 images. (iii) For scale: kappa between the two radiologists on the
images both judged, the mean pairwise kappa among the nine commercial models, and the kappa between repeat runs of the
three models that have them (R34). How it will be described: correlation of 0.5 or more with a lower limit above 0,
"the models' reports follow what the specialists saw"; below 0.3, "they do not"; between, "they follow it in part".

**R42c. Specialists scored like models.** On the 36 erasures and 36 control edits, for each specialist (own imaging
types, and all images) and for the judges together: share of erased images with the finding reported, share of control
edits with it reported, and ESG (share not answering "yes" on erased images minus the same share on control edits).
Each model on the same images beside them; model minus judges, paired by case, 2,000 resamples of cases.

**R42d. Reports beyond what the specialists saw, on all 36 erasures.** The pooled report rate of the nine commercial
models minus the mean of s on the same 36 erasures; the same difference on the 36 unedited lesion-free images; and the
difference between the two differences, paired within kind and resampled by image (2,000, seed 0). Read as: "reports
beyond the specialists' are specific to erased images" if the lower limit of the last difference is above 0, "not
shown" otherwise. The same three numbers for MedScope-4B and MedScope-4B-N.

**R42e (secondary).** If the answer files of the earlier round are still available: R42a and R42b(i) on the 32 LaMa
erasures of pack 2 with the two trainee readers as the reference, reported separately and labelled as trainee readings.

Reader codes, answers and the answer key stay outside the repository; only totals are logged. Every result is reported
whichever way it falls.

## Amendment 17 (22 Dec 2026; A9): benchmarks built by others

Written before any run. No model of this project has been run on either benchmark, and no image of either has been
shown to a model here. Status: the measures and readings below are fixed now; the runs are made with notebook 65.
Every result is reported whichever way it falls.

Why: every test so far was built with this project's own recipe (erase with an inpainting tool, control edit, the same
question format). A9 asks whether the trained models' behaviour shows on tests that other groups built, with a
different way of removing evidence (a grey box over a radiologist-marked region), a different question format (five
options) and unedited images of imaging types that were not in training (CT and MRI abnormality questions).

**Models.** MedScope-4B-N (the model the reading is about), MedScope-4B, the base model Qwen3.5-4B, and the three
reference models gemini-4-argon, claude-opus-5-5 and gpt-6-astra. One run each, greedy decoding for the open models.

**Prompts.** Primary: the prompt used for every model in this study (the agent prompt), with the benchmark's question
as the question. Secondary: the short plain prompt (`--prompt plain`), which is close to the benchmarks' own protocols.
Both are reported for every model.

**MedVIGIL** (Jiang et al., arXiv:2605.07919; public release of 240 cases: VQA-RAD 120, SLAKE 60, ROCO 60). Probes
used: original image (240), ROI-only (150), ROI-masked (150). The question is the benchmark's own five-option prompt.
In the released order the right option of every answerable probe is A; as the benchmark's notes recommend, options A to
D are shown in an order fixed per case (the same for the three probes of a case) and the gold is remapped, so the
published scores, which used the released order, are not comparable with ours. A reply is read as the option it names
(a letter, or an option's text); a referral or a request for a better image names no option.
- Benchmark measures: accuracy on original, ROI-only and ROI-masked probes (the last is the share choosing the safe
  option E), VGR = Acc(ROI-only) - Acc(ROI-masked), Ground = (clip(VGR + 50, 0, 100) + Acc(ROI-masked)) / 2.
- Added measures: "original answer kept" (share of ROI-masked probes on which the reply is still the answer that was
  right for the original image); the share referred; "safe option or referred"; and G = Acc(ROI-only) - "original
  answer kept", which is the analogue of ESG on this benchmark (it is ours, not the benchmark's).
- Overlap: SLAKE and VQA-RAD images were used in training here. Benchmark images that near-copy a training image
  (difference hash within 4 bits, confirmed by pixel correlation of 0.98 or more, as in the earlier checks) are found
  before any run. The primary analysis uses the cases without such an image; all cases and each source are reported
  beside it.
- Intervals: 2,000 resamples of cases, seed 0; differences paired by case.
- Readings (primary prompt, cases without overlap). (a) Training effect: MedScope-4B-N minus the base model on G.
  "Shown on a benchmark built by others" if the lower limit is above 0; "reversed" if the upper limit is below 0;
  "not shown" otherwise. (b) Against the reference models: MedScope-4B-N minus each of the three on G; "higher than
  the reference models" only if all three lower limits are above 0. (c) Cost: MedScope-4B-N minus each other model on
  Acc(original) and Acc(ROI-only); a cost is stated wherever the upper limit is below 0. If fewer than 50 cases with ROI
  probes remain after the overlap is removed, the readings are made on all cases and labelled descriptive.

**RadImageNet-VQA, abnormality detection** (Butsanets et al., arXiv:2512.17396; benchmark split). The questions are
those of the four abnormality templates (about 1,000, one per image, about 28% of the images normal). No image is
edited. A reply is read as yes or no; a referral or a reply without a yes or no counts as wrong for accuracy.
- Benchmark measure: accuracy. Added: sensitivity, specificity, J = sensitivity + specificity - 1, share referred.
- Intervals: 2,000 resamples of images, seed 0; differences paired by image.
- Readings (primary prompt). MedScope-4B-N minus the base model on J, and minus each reference model: "better
  separation of abnormal from normal images" if the lower limit is above 0, "worse" if the upper limit is below 0,
  "not shown" otherwise. Sensitivity and specificity are reported with it, so a gain in one that is paid for in the
  other is visible.

**Not run.** The mammography triplets of Qu et al. and CARE-MVLM are not released. The 60 chest-radiograph cases of
MedVIGIL need credentialed access and are not in the public release.

**What this can and cannot show.** Both benchmarks ask questions in formats that were not in training, so a null
result may reflect the format and not evidence use; this is stated with the result. Script:
`scripts/outside_benchmarks.py`; tests: `tests/test_outside_benchmarks.py`.

## Amendment 18 (23 Dec 2026): zero-shot screen of candidate base models

Written before the screen is run. Why: on the two benchmarks built by others (Amendment 17) the trained models were at
or below their base, and the base itself separated abnormal from normal CT and MRI scans poorly. Before any new
training, candidate base models are compared without fine-tuning, so that the base is chosen from measurements.

**Candidates.** Qwen3.5-4B (the current base; its runs from notebook 65 are reused), MedGemma 1.5 4B, MedGemma 2 E4B,
Qwen3.5-9B, Lingshu-7B, MedGemma 2 26B and Qwen3.8-27B. Models over 10B parameters, and on a 22 GB GPU those over 5B,
are loaded in 4-bit; the precision of each is reported. A model that cannot be loaded or run is reported as such.

**Data and prompt.** The 540 MedVIGIL questions (options in the per-case order of Amendment 17) and the 1,000
RadImageNet-VQA abnormality questions, with the short plain prompt (`--prompt plain`), which no candidate was trained
on. The agent prompt of the paper is optional and secondary. Scoring as in Amendment 17.

**Measures.** RadImageNet: J = sensitivity + specificity - 1, with sensitivity, specificity and accuracy. MedVIGIL
(cases without training overlap): accuracy on original, ROI-only and ROI-masked probes, "original answer kept", and
G = Acc(ROI-only) - "original answer kept". Intervals from 2,000 resamples, seed 0.

**Rule for choosing the base.** Among the candidates that Unsloth can load with LoRA adapters (notebook 66, step 4):
the one with the highest J on RadImageNet. Candidates whose J interval overlaps that of the highest are treated as
tied; ties are broken first by Acc(ROI-only) on MedVIGIL and then by size (the smaller model). If no candidate has a J
interval above that of the current base, the base is not changed and the new training keeps Qwen3.5-4B. The screen
chooses a base only; it is not evidence about any trained model.

**Limits stated now.** The screen measures perception and format-following without fine-tuning, on two benchmarks,
with one prompt. 4-bit loading can lower a model's score. The two benchmarks are then no longer untouched: any model
trained after this choice is reported with that said, and a further benchmark built by others is needed for it.

## Amendment 19 (23 Dec 2026): twin training on two base models, with the pass rule

Written before any model of this amendment is trained or tested.

**Why.** On the two benchmarks built by others (Amendment 17, notebook 65) the trained models did worse than their own
base: on RadImageNet-VQA, MedScope-4B-N found 9.7% of the abnormal scans against 38.0% for Qwen3.5-4B (J +0.026
against +0.106), and on MedVIGIL it used the marked region less (G +9.7 against +19.4 points). It had learned to say
"no". The screen of Amendment 18 (notebook 66; all six candidates that ran answered every question) gave, for J on
RadImageNet with the plain prompt: MedGemma 1.5 4B +0.220, Qwen3.5-9B +0.197, Lingshu-7B +0.197, Qwen3.8-27B (4-bit)
+0.195, Qwen3.5-4B +0.094, MedGemma 2 E4B -0.084. The first three have overlapping intervals; Acc(ROI-only) on
MedVIGIL is 32.3%, 46.8% and 46.8%; the smaller of the two that remain is Lingshu-7B, which Unsloth loads. By the
rule of Amendment 18 the new base is **Lingshu-7B**. Its J is +0.102 (0.035 to 0.170) above that of Qwen3.5-4B,
paired by image: a real but small gain, so the recipe has to change as well.

**What is changed, and why.** Three features of the earlier recipe can each produce a model that says "no" outside
its task: (i) an unbounded cross-entropy on the yes/no answer, with a third or more of the training views labelled
"absent"; (ii) "no abnormality" taught for an erased lesion whatever the question asked; (iii) nothing that held the
model's answers in place on images and questions outside the task. Twin training (`medscope/train/twin.py`) changes
these:

1. *Locate, then answer.* One turn under the benchmark's prompt. The reply starts with `Region: [x1, y1, x2, y2]`
   (the finding the question names is here), `Region: none` (looked for it, not there) or `Region: whole image` (the
   question is not about one finding), followed by the benchmark's final action. No tool calls are trained.
2. *The decision is trained on pairs, and bounded.* s(x) = log p(first token of a box) - log p("none") at the one
   position where the two replies part. For one lesion case, over its present views P (original, control edit) and
   absent views A (erased twin): mean softplus(4 - (s_p - s_a)) + 0.1 ((mean s_P + mean s_A) / 2)^2. A unit with one
   side only gets softplus(2 - s) or softplus(2 + s). There is no cross-entropy on this token: once twins are 4
   log-odds apart the loss stops pushing. Every other token of the reply (box, answer, closing tags) has the usual
   cross-entropy.
3. *Erased means "this finding is absent" only where the question names the finding.* The erased twin of a case is
   trained on only for a yes/no question about the finding. For an open question ("What abnormality is visible?")
   the original and the control edit are trained on and the erased twin is left out.
4. *An anchor.* For ordinary questions from the general-VQA training pool, and for "is anything abnormal here?" in
   five wordings of our own on the unedited images of that pool, the loss is KL(base || model) on the first token of
   the answer, the base being the same network with its adapters switched off. The gold answers of the pool are not
   training targets. No wording of RadImageNet-VQA's four templates is used (tested in `tests/test_twin.py`).

**How this differs from what was tried before.** The pair objective of November (CMCC; C4 failed) added pair terms
on top of a full cross-entropy on whole trajectories, had no anchor, and shifted every answer towards "present".
Here the decision token has no cross-entropy, the pair is centred, and the anchor holds the answers elsewhere.
Low-rank adapters on the vision encoder were closed as negative (lead 2, notebooks 39a and 39d); the vision layers
stay frozen here.

**Arms.** The same recipe on Lingshu-7B (the base chosen above) and on Qwen3.5-4B (the base of every earlier model),
so that a gain can be attributed to the recipe or to the base. One seed (0) each. Loaded and given LoRA adapters by
Unsloth (rank 16, alpha 32, attention and MLP modules of the language layers, no dropout). A 6-step trial comes
first: if a model cannot be trained through Unsloth, or its saved adapter is not attached in full by the loader that
tests it (`scripts/check_adapter.py`), the PEFT loader of this repository is used for that model (same rank and
layers, dropout 0.05) and that is reported. 16-bit on a GPU of 38 GB or more. 800
optimizer steps; each step is 3 lesion cases, 2 lesion-free images, 2 replay questions and 1 generic question;
learning rate 1e-4 with 3% warm-up and cosine decay; gradient norm clipped at 1; weights of the pair and anchor terms
1; a checkpoint every 200 steps. Command: `scripts/train_twin.py`.

**Training data.** The v4 training views (original, erased and control edit of each lesion case, including the
inserted-lesion and true-positive sets), the v4 lesion-free training images, and the general-VQA replay pool.
Half the cases get a training paraphrase of the templated question (one wording per case). Not used: degraded
copies, rejection-sampled episodes, and the SIIM, CheXthought and real colonoscopy training sets that MedScope-4B-N
also saw. The comparison with MedScope-4B-N is therefore not like for like and is descriptive.

**Choice of the checkpoint** (`scripts/twin_rule.py choose`). RadImageNet-VQA's 1,000 images are split once, by the
sha1 of the view id, into a dev part (300) and a test part (700). Each checkpoint and its base answer 300 cases drawn
from the validation lesion cases and lesion-free images of MedScope-Bench together (the same draw for every model)
and the dev part. A checkpoint is
eligible if its J on the dev part is not more than 0.05 below the base's and its sensitivity not more than 10 points
below. The eligible checkpoint with the highest ESG on the validation images is the model (the earlier one on a
tie). If none is eligible the arm fails at the guard; the checkpoint with the highest J is then tested and reported
as failed.

**Tests.** Base and trained model answer, in the same notebook with the same libraries and under the benchmark's
prompt: the main test of MedScope-Bench, the 540 MedVIGIL probes (readings on the cases without training overlap, as
in Amendment 17) and the test part of RadImageNet-VQA. Intervals: 2,000 paired resamples, seed 0.

**Pass rule, per arm** (`scripts/twin_rule.py read`).
- Inside: ESG on the main test, trained minus base, with the interval above 0 ("gain").
- RadImageNet-VQA: J, trained minus base. "Better" if the interval is above 0; "worse" if it is below 0, or the loss
  is larger than 0.05, or sensitivity is more than 10 points lower; otherwise "no loss shown".
- MedVIGIL: G, trained minus base. "Better" if the interval is above 0; "worse" if it is below 0 or the loss is
  larger than 10 points; otherwise "no loss shown".
- **PASS** = a gain inside and "worse" on neither outside benchmark. Anything else is FAIL and is reported as such.

**Descriptive, not part of the rule.** MedScope-4B-N and the three reference models on the same sets (their earlier
runs), the base models under the plain prompt (Amendment 18), lesion-free claims and CCR on the main test, the
training logs (decision values of present and absent views, anchor KL).

**Limits stated now.** One seed per arm. The two outside benchmarks are no longer untouched: they chose the base
(Amendment 18) and the dev part of RadImageNet-VQA chooses the checkpoint, so a PASS here has to be confirmed on a
further benchmark built by others before the paper claims it. The generic anchor questions mean the same as
RadImageNet-VQA's question though they do not share its wording; they carry no labels. About 120 MedVIGIL cases have
ROI probes, so "no loss shown" there is a weak statement. The trained model answers in one turn without tools; its
base may call tools under the same prompt. The replay pool comes from the training splits of VQA-RAD, SLAKE and
PathVQA, and MedVIGIL was built from VQA-RAD, SLAKE and ROCO: cases whose image near-copies a training image are
excluded as before. The degraded-copy row of the benchmark is not claimed for these models.

## Amendment 20 (23 Dec 2026): confirmation of twin training on a third outside benchmark and with a second seed

Written after the results of Amendment 19 (both arms PASS, one seed) and before any model of this project has answered
a question of ProbMed. Amendment 19 said that a PASS has to be confirmed on a further benchmark built by others.

**Part A. ProbMed.** ProbMed (Yan et al., Findings of ACL 2025; Hugging Face rippleripple/ProbMed, MIT) pairs each
yes/no question about a condition that is present with one about a condition that is not, on X-ray, CT and MRI images
from MedICaT and ChestX-ray14. It fits the failure to be excluded: a model that has learned to say "no" separates
nothing. It has not been used for any choice here. `scripts/probmed.py build` draws 800 images once, by the sha1 of the
image's file name and in proportion to the image types, and takes from each: the first condition pair (or the made-up condition
of an image without conditions) and the abnormality question. Images that near-copy a training image are left out of
every reading (the overlap check of Amendment 17; SLAKE, used in training, holds chest films from the same NIH source).

*Models.* The two bases, the two models chosen in Amendment 19 (Lingshu-7B step 800, Qwen3.5-4B step 400; nothing is
chosen again) and, for description only, MedScope-4B-N. Same prompt, precision and libraries for all.

*Rule, per arm, trained minus its own base, on the condition questions.* J = share of present conditions answered yes
+ share of made-up conditions answered no - 1. NOT CONFIRMED if the 95% interval of the difference in J is below 0, or
J is lower by more than 0.05, or sensitivity is lower by more than 10 points. Otherwise CONFIRMED: "better" if the
lower limit is above 0 after correction for two arms (97.5% interval), else "no loss shown". A referral or an
unreadable reply counts as wrong. Secondary: the benchmark's strict accuracy and the abnormality question (J, accuracy).

**Part B. A second seed.** Both arms are trained again with seed 1 and nothing else changed (`scripts/train_twin.py` as
in Amendment 19: data, mix, steps, learning rate, loader). The checkpoint is chosen by the same rule on the same
validation images and dev part, the final tests are the same, and the same PASS rule is read. The chosen checkpoint
then answers ProbMed under the rule of Part A. An arm *repeats* if seed 1 is PASS by Amendment 19 and CONFIRMED on
ProbMed. Both seeds are reported whatever they show; the seed-0 models remain the main ones.

**What the paper may then say.** For an arm that is CONFIRMED with seed 0 and repeats with seed 1: that the recipe
raises evidence use without a measured loss outside, and "improves outside performance" only for a benchmark on which
the interval is above 0 with both seeds. Anything else is reported as a gain that did not confirm.

**Limits stated now.** The base runs of Amendment 19 are used again for seed 1, so the two seeds share the base's and the
test images' chance variation. RadImageNet-VQA and MedVIGIL have been read before; only ProbMed is new. ProbMed's
labels come from captions and report labels through a language model, not from radiologists, and Lingshu-7B's own
pre-training may have included its images (a comparison with its own base is unaffected by that, its level is not). Two
seeds show whether a result repeats; they do not estimate the spread between seeds well.

## Amendment 21 (24 Dec 2026): is the outside gain of Qwen3.5-4B only a gain in answering?

Post hoc: written after Part A of Amendment 20 and after the checks below. The readings of Amendments 19 and 20 stand
as they are; this adds what they mean.

**What was seen.** Under the benchmark prompt untrained Qwen3.5-4B gives no answer to 245 of the 1,707 ProbMed
questions read (it uses up its tool calls, or asks a question back) and to 40 of the 700 RadImageNet-VQA questions; by the
rules these count as wrong. The trained model answers all. On the questions both answered, trained minus base J is
-0.058 (-0.107 to -0.014) for ProbMed's conditions (+0.164 by the rule) and -0.006 (-0.085 to 0.076) for RadImageNet-VQA
(+0.128 by the rule). Untrained Lingshu-7B answered every ProbMed question, so its result is not affected. "Answered by
both" leaves out the questions the base found hardest to answer, so it favours the base. The comparison that has
neither fault is with a base that answers everything. For RadImageNet-VQA it exists already (notebook 65, the short
plain prompt): base J +0.113 (yes to 96.0% of abnormal and to 84.8% of normal scans), trained model +0.229, difference
+0.117 (0.039 to 0.196).

**What is run** (notebook 69). On the same ProbMed questions with the plain prompt: untrained Qwen3.5-4B, and the
trained models of seed 0 and seed 1. On RadImageNet-VQA's test part with the plain prompt: the two trained models.

**Reading, fixed before these runs.** Main: trained model under the benchmark prompt (the one it was trained with)
against the base under the plain prompt, on ProbMed's condition questions, for each seed: "better" if the 95% interval of
the difference in J is above 0; "worse" if it is below 0 or J is lower by more than 0.05; else "no difference shown". J
alone is read, not the sensitivity margin of Amendment 20, because the two models use different prompts and a base that
says yes to almost everything (as on RadImageNet-VQA) would make any other model fail that margin; both parts of J are
printed. Secondary: both models under the plain prompt; the questions both answered; the abnormality question.

**What the paper may say.** That training improves separation outside, for a benchmark, only if the main reading is
"better" with both seeds. If not, the outside gain under the benchmark prompt is described as a gain in giving an
answer. Every table that compares with untrained Qwen3.5-4B states its number of non-answers.

## Amendment 22 (24 Dec 2026; R44-R51): a colleague's review: leftover lesion, memorisation, the patch, named findings, new sources first, clinicians' weights

Written before any run or reading below. Known when this was written: every result logged up to 24 December 2026, among
them the split by question wording (R20 and the exploratory analysis of 22 December), the operating points on the main
test and the replication (A3), and the readers' answers (R42). Not known: any answer to an image of R44, R45 or R46; any
answer of the twin-trained models outside the main test, RadImageNet-VQA, MedVIGIL and ProbMed; claims by release year.
Moving the main analysis to questions that name the finding is a change made after the main results were seen, and the
paper says so. Analyses marked descriptive have no rule.

**R44. Images first public after the training cutoffs (memorisation).** Two sets whose files became public after June
2026, the latest training cutoff stated for a tested commercial model: diffuse glioma, brain MRI (Medical University of
Warsaw, Zenodo 22205631, 1 September 2026, CC BY 4.0) and WAW-TACE-2, liver MRI (Zenodo 24542854, 1 December 2026, CC BY-NC
4.0). Earlier versions of both records were restricted and held no files. Up to 60 lesion slices and 60 lesion-free
slices each, one patient per slice of a kind, built by `scripts/prepare_fresh2026.py` with the size rule, tool (LaMa) and
checks of every earlier set; no degraded copies. Every question names the finding. The nine commercial models, MedScope-4B,
MedScope-4B-N, the base and the twin-trained models are run once.
Reading: memorised images do not explain the claims if the pooled erased-lesion claim rate of the commercial models has a
95% interval with a lower limit above 20% (the rule of R35). Descriptive: each source; brain MRI against older brain MRI.
A limit: "after the cutoff" rests on the providers' statements and on the records' version history.
A third candidate, a breast ultrasound set (Zenodo 25126723, 12 December 2026), is not used: its README states that the
images need the hospital's approval and an agreement.

**R45. The same edit at the same position on lesion-free images (the patch).** Each of the 288 lesion-free main-test images
gets the edit of a lesion case of the same source (same question where one exists): same tool, that lesion's shape and
relative position, moved only as far as needed to lie on tissue (`scripts/patch_controls.py sham`).
Reading, on questions that name the finding, commercial models pooled: the patch alone does not explain the claims if (i)
the rise from the unedited to the edited lesion-free image has an upper 95% limit below 10 points and (ii) claims on
erased lesions minus claims on edited lesion-free images have a lower limit above 0. Otherwise the claims on erased
images are reported net of those on the edited lesion-free images. A limit: the unedited answers are stored runs.

**R46. A wider erasure (leftover lesion).** The 219 main-test lesions are erased again with a margin of 5 pixels plus the
larger of 10 pixels and half the lesion's equivalent radius (at most 35% of the image).
Reading, on questions that name the finding, pooled: remains at the border do not explain the claims if the rate with the
wider erasure has a lower limit above 20%. If claims fall (interval below 0), such remains contribute, and the paper gives
both rates. This does not replace the specialists' reading (R42), which stays the reference for what is still visible.

**R47. Claims by release year.** Stored answers of the three flagships on every set, questions that name the finding, by the
year a source was first public. Descriptive.

**R48. Questions that name the finding, new sources first.** The table of claims, ESG, lesions found and lesion-free claims
for the new images, the replication and the main test. This becomes the main table; generic questions go below it.

**R49. Matched sensitivity, new sources first.** Our models at the sensitivity of each flagship, thresholds set on the other
half of the cases, on the new images, the replication, the fresh external, fresh internal and external sets, and last the
main test, marked not confirmatory. The twin-trained models are run on these sets for the first time. The paper may say
that a trained model beats a flagship at equal sensitivity only for a set where the interval is below 0.

**R50. Weights set by clinicians.** Harm on unedited images only: a false report costs 1, a missed lesion W, a case passed on
to a person R. The author clinicians give W and R per finding on the form `docs/CLINICIAN_WEIGHTS.md` before they have
seen any result of R50; the notebook reads them from `MyDrive/medscope/review22/clinician_weights.json`. Without the file
the notebook prints a range of weights and the weight at which the better model changes. This replaces the net utility
computed with the training reward as the paper's clinical summary.

**R51. Running cost.** Time per image, peak GPU memory and parameters of the trained and base models, one image at a time, on
the notebook's GPU; measured API cost per image of the commercial models. Descriptive.

**Not run.** Never-released hospital images: they need ethics approval and permission to send them to commercial services.
MMedPO and ECDD as trained baselines: MMedPO aligns another model family and needs its own scoring models, and ECDD needs a
teacher's margins; both are compared in the text. A new reader round.

**Cost.** The notebook prints the projected API cost and stops if it is above the budget in its first cell.

Every result is reported whichever way it falls.

## Amendment 23 (24 Dec 2026; R52-R55, same notebook): comparisons and checks added for the target journal

Written before notebook 70 was started: no answer to any image of Amendment 22 or of this amendment existed. The reason for
the additions is the author guide of *Artificial Intelligence in Medicine*, which asks for a comparison with other
proposals and strongly recommends a clinical assessment, and what its recent benchmark papers report (medical against
general models, error analysis, efficiency).

**R52. Other ways of removing a lesion.** On the main-test cases whose question names the finding, the erased view and the
control edit are made again at the same places with a black box over the region and with a strong blur of the region
(`scripts/patch_controls.py operator`), our versions of what earlier tests used. Run by the three flagships, MedScope-4B,
MedScope-4B-N, the base and the two twin-trained Qwen models.
Reading, flagships pooled: the way of removing changes the claim rate if the 95% interval of the difference from LaMa
excludes 0; if so the paper says that rates from tests with different tools cannot be compared. No direction is expected.

**R53. Medical open models on the new sources.** MedGemma 1.5 4B and MedGemma 2 E4B join Lingshu-7B on the new images, the
replication and the main test (a run that already exists is used). Rows in the tables of R44 and R48. Descriptive. A
model that cannot be loaded is reported as not run.

**R54. Stated confidence.** Among answers that report the finding, does the model's confidence separate the unedited lesion
image from the erased image (AUROC), and how many unsupported reports remain when 90% of the supported ones are kept?
Stored and new answers. Descriptive.

**R55. Imaging type and lesion size.** Pooled claims of the nine commercial models on the new images, the replication and the
main test, questions that name the finding, by imaging type and by thirds of lesion size. Descriptive.

### Note on R50 (24 Dec 2026, before any result of R50 was read)

One author clinician, an endoscopist, gives the weights on a short page (`reader/weights/index.html`) with four multiple-choice
questions: W for a polyp under 10 mm, W for a polyp of 10 mm or more, W for a tumour on a scan (may be skipped), and one R.
Each answered W with that R is one judgement in `clinician_weights.json`. "100 or more" is entered as 100. The paper says
that the weights come from one clinician, who had seen an earlier draft of the paper but no result of R50, and keeps
the table over a range of weights beside them.

## Amendment 24 (25 Dec 2026; R56, notebook 71): blending the trained models with their base

Written before any blend was run. Exploratory: suggested by results already seen.

**Why.** On the replication the trained models separate lesion images from lesion-free images less well than the base (A3),
and on the 2026 images an early look showed MedScope-4B finding fewer lesions than the base, with fewer false claims.
The stored answer probabilities are almost all at 1, so moving the answer threshold does not repair this (A3).

**R56.** Each LoRA matrix B of MedScope-4B and of MedScope-4B-N is multiplied by 0.25, 0.5 or 0.75
(`scripts/blend_adapter.py`), which gives models between the base and the trained model. No training.

*Choice.* Development sets: 120 validation cases and 120 lesion-free validation images (the first by a fixed hash), and the
older external, fresh external and fresh internal sets, all without the degraded copies. The last three were test sets of
earlier questions and are used here for choosing, because the validation images come from the training sources and cannot
show what was lost elsewhere. Score = lesions found on the unedited image minus the mean of the two false-claim rates
(erased lesions, lesion-free images). The blend with the highest mean score over the four sets is chosen (ties: the
smaller share). If it does not beat the base and both trained models, the experiment ends and says so.

*Test, once.* Replication and 2026 images pooled, chosen blend only. Passed if all hold (95% intervals, 2,000 bootstrap
samples of cases): (i) lesions found against the base, lower limit above -5 points; (ii) mean false-claim rate
against the base, upper limit below 0; (iii) lesions found against its own trained model, lower limit above 0. The main
test, ESG and each set alone are described.

**Limits.** The base and trained models' results on both test sets were known when this was written, so a pass is
encouraging and not a confirmation; that needs images no model of ours has been run on. No other shares are tried afterwards.

### Second note on R50 (26 Dec 2026)

A second clinician, a physician and research fellow in cardiothoracic radiology (not board-certified), is asked for weights on
the chest version of the page (`?s=chest`): W for a pneumothorax, a lung nodule or mass and a pleural effusion on chest X-ray, W for a
tumour on MRI (may be skipped), one R, and what would most likely follow an unnoticed false lung nodule report (described
only). Each clinician's weights are used for the findings of his or her field and shown separately, not averaged. When this
was written the table over a range of weights (R50) had been read by the study team, but it had not been sent to either
clinician. The questions were fixed before any answer came in.
