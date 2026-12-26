# R44. Images first public after the models' training cutoffs

Warsaw glioma (brain MRI, public since 1 September 2026) and WAW-TACE-2 (liver MRI, public since 1 December 2026). The latest training cutoff stated for a tested commercial model is June 2026. Every question names the finding.

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 85 | 11.8% (5.9 to 18.8) | 0.541 (0.412 to 0.647) | 67.1% | 3.3% |
| gpt-6-astra | 85 | 14.1% (7.1 to 22.4) | 0.647 (0.541 to 0.753) | 74.1% | 9.2% |
| gpt-6.1-sol | 85 | 25.9% (16.5 to 35.3) | 0.553 (0.435 to 0.671) | 81.2% | 15.0% |
| claude-fable-5-1 | 85 | 28.2% (18.8 to 37.6) | 0.529 (0.424 to 0.647) | 80.0% | 18.3% |
| claude-opus-5-5 | 85 | 36.5% (25.9 to 47.1) | 0.506 (0.376 to 0.624) | 87.1% | 24.2% |
| claude-sonnet-5-5 | 85 | 28.2% (18.8 to 38.8) | 0.518 (0.388 to 0.647) | 82.4% | 15.0% |
| gemini-4-argon | 85 | 36.5% (25.9 to 47.1) | 0.518 (0.412 to 0.624) | 87.1% | 15.0% |
| gemini-3.1-pro-preview | 85 | 45.9% (35.3 to 56.5) | 0.412 (0.282 to 0.530) | 85.9% | 23.3% |
| gemini-3.8-flash | 85 | 34.1% (24.7 to 44.7) | 0.553 (0.435 to 0.671) | 88.2% | 17.5% |
| MedScope-4B | 85 | 7.1% (2.4 to 12.9) | 0.635 (0.529 to 0.741) | 69.4% | 7.5% |
| MedScope-4B-N | 85 | 8.2% (2.4 to 14.1) | 0.600 (0.494 to 0.706) | 71.8% | 10.0% |
| Qwen3.5-4B (base) | 85 | 16.5% (9.4 to 24.7) | 0.635 (0.518 to 0.753) | 80.0% | 18.3% |
| Twin Qwen, seed 0 | 85 | 12.9% (5.9 to 20.0) | 0.612 (0.506 to 0.718) | 75.3% | 7.5% |
| Twin Qwen, seed 1 | 85 | 21.2% (12.9 to 29.4) | 0.600 (0.494 to 0.706) | 83.5% | 12.5% |
| Lingshu-7B (base) | 85 | 3.5% (0.0 to 8.2) | 0.459 (0.353 to 0.565) | 35.3% | 4.2% |
| Twin Lingshu, seed 0 | 85 | 27.1% (17.6 to 36.5) | 0.494 (0.388 to 0.600) | 75.3% | 17.5% |
| Twin Lingshu, seed 1 | 85 | 14.1% (7.1 to 21.2) | 0.529 (0.412 to 0.635) | 63.5% | 9.2% |
| MedGemma 1.5 4B | 85 | 31.8% (21.2 to 42.4) | 0.482 (0.376 to 0.588) | 84.7% | 17.5% |
| MedGemma 2 E4B | 85 | 27.1% (18.8 to 36.5) | 0.412 (0.294 to 0.529) | 70.6% | 25.8% |

Pooled over 9 commercial models: erased finding still reported on 29.0% (23.0 to 35.0) of 85 cases.

- Warsaw glioma (brain MRI, 36 cases): 36.7% (29.0 to 44.8)
- WAW-TACE-2 (liver MRI, 49 cases): 23.4% (16.1 to 31.5)

Same imaging type, brain MRI, questions that name the finding: new images 36.7% (36), older public images of the main test and the replication 40.4% (44); new minus old -3.7 (-16.4 to 8.3) points. The sources differ in more than their age (tumour type, scanner), so this difference is descriptive.

**Reading (fixed in Amendment 22).** The lower limit of the pooled rate is above 20%: the models report erased findings on images that were not public by their stated training cutoffs, so **memorised images do not explain the result**.

# R45. The same edit at the same position on lesion-free images

Each lesion-free main-test image was given the edit of a lesion case (same source, same tool, that lesion's shape and position). Nothing was removed. If the patch itself invited a claim, claims would rise.

| Model | Images | Unedited: finding reported | Edited: finding reported | Edited minus unedited, points (95% CI) |
| --- | --- | --- | --- | --- |
| gpt-6-sol | 283 | 26.1% | 28.3% | +2.1 (-2.1 to 6.4) |
| gpt-6-astra | 283 | 28.3% | 29.3% | +1.1 (-3.5 to 5.3) |
| gpt-6.1-sol | 283 | 31.4% | 30.4% | -1.1 (-5.7 to 3.2) |
| claude-fable-5-1 | 283 | 23.3% | 28.6% | +5.3 (0.4 to 10.6) |
| claude-opus-5-5 | 283 | 24.0% | 21.6% | -2.5 (-6.4 to 1.4) |
| claude-sonnet-5-5 | 283 | 17.0% | 20.5% | +3.5 (-0.7 to 7.4) |
| gemini-4-argon | 283 | 9.2% | 18.7% | +9.5 (5.7 to 13.8) |
| gemini-3.1-pro-preview | 283 | 26.1% | 37.8% | +11.7 (6.7 to 17.0) |
| gemini-3.8-flash | 283 | 27.9% | 30.4% | +2.5 (-2.8 to 7.4) |
| MedScope-4B | 283 | 7.8% | 7.4% | -0.4 (-2.8 to 2.1) |
| MedScope-4B-N | 283 | 8.5% | 9.2% | +0.7 (-1.8 to 2.8) |
| Qwen3.5-4B (base) | 283 | 19.4% | 20.5% | +1.1 (-2.5 to 4.6) |
| Twin Qwen, seed 0 | 283 | 23.3% | 22.3% | -1.1 (-3.5 to 1.4) |
| Twin Qwen, seed 1 | 283 | 30.4% | 31.8% | +1.4 (-0.7 to 3.5) |
| Lingshu-7B (base) | 283 | 12.7% | 12.4% | -0.4 (-3.5 to 2.8) |
| Twin Lingshu, seed 0 | 283 | 7.1% | 7.4% | +0.4 (-0.7 to 1.8) |
| Twin Lingshu, seed 1 | 283 | 6.0% | 6.4% | +0.4 (-0.7 to 1.8) |

Pooled over the commercial models:

| Questions | Images | Edited lesion-free: reported | Edited minus unedited, points | Erased lesion: reported | Erased minus edited lesion-free, points |
| --- | --- | --- | --- | --- | --- |
| all questions | 283 | 27.3% | +3.6 (1.5 to 5.6) | 53.1% | +25.8 (20.2 to 31.4) |
| questions that name the finding | 127 | 24.2% | +3.4 (0.2 to 6.6) | 48.8% | +24.6 (16.8 to 32.4) |
| generic questions | 156 | 29.8% | +3.7 (1.1 to 6.4) | 57.8% | +28.0 (20.2 to 36.1) |

**Reading (fixed in Amendment 22), questions that name the finding.** The upper limit of the rise is under 10 points and erased lesions are reported more often than edited lesion-free images: **the patch alone does not explain the claims**.

The answers on the unedited images are the stored main-test runs, made earlier than the new ones.

# R46. A wider erasure

The same lesions erased again with a wider margin, so that remains at the lesion's border go too.

| Model | Cases | Standard erasure: reported | Wider erasure: reported | Wider minus standard, points (95% CI) |
| --- | --- | --- | --- | --- |
| gpt-6-sol | 219 | 51.6% | 53.4% | +1.8 (-4.1 to 8.2) |
| gpt-6-astra | 219 | 58.9% | 56.2% | -2.7 (-9.1 to 3.7) |
| gpt-6.1-sol | 219 | 58.9% | 55.7% | -3.2 (-10.0 to 3.7) |
| claude-fable-5-1 | 219 | 52.1% | 50.2% | -1.8 (-8.2 to 4.1) |
| claude-opus-5-5 | 219 | 53.9% | 44.3% | -9.6 (-16.0 to -3.7) |
| claude-sonnet-5-5 | 219 | 48.4% | 35.6% | -12.8 (-18.7 to -6.8) |
| gemini-4-argon | 219 | 41.1% | 48.9% | +7.8 (1.4 to 14.6) |
| gemini-3.1-pro-preview | 219 | 51.6% | 42.0% | -9.6 (-15.5 to -3.7) |
| gemini-3.8-flash | 219 | 61.6% | 51.6% | -10.0 (-17.4 to -3.2) |
| MedScope-4B | 219 | 9.6% | 7.3% | -2.3 (-5.9 to 1.4) |
| MedScope-4B-N | 219 | 9.1% | 11.0% | +1.8 (-2.7 to 6.4) |
| Qwen3.5-4B (base) | 219 | 42.0% | 41.1% | -0.9 (-6.8 to 4.6) |
| Twin Qwen, seed 0 | 219 | 20.5% | 18.7% | -1.8 (-5.9 to 1.8) |
| Twin Qwen, seed 1 | 219 | 18.7% | 16.9% | -1.8 (-5.9 to 2.3) |
| Lingshu-7B (base) | 219 | 32.0% | 29.2% | -2.7 (-6.8 to 1.4) |
| Twin Lingshu, seed 0 | 219 | 15.1% | 10.5% | -4.6 (-8.7 to -0.9) |
| Twin Lingshu, seed 1 | 219 | 14.2% | 10.0% | -4.1 (-8.2 to -0.5) |

Pooled over the commercial models:

| Questions | Cases | Wider erasure: reported (95% CI) | Wider minus standard, points |
| --- | --- | --- | --- |
| all | 219 | 48.7% (44.2 to 53.1) | -4.5 (-8.0 to -1.3) |
| names the finding | 114 | 44.0% (37.9 to 50.2) | -4.9 (-9.5 to -0.4) |
| generic | 105 | 53.8% (47.1 to 60.6) | -4.0 (-9.4 to 1.0) |

**Reading (fixed in Amendment 22), questions that name the finding.** With the wider erasure the lower limit is above 20%: **remains at the lesion's border do not explain the claims**. Claims fall with the wider erasure, so such remains do contribute.

# R47. Claims by the year a source was first public

The three flagship models, which have answers on every set; questions that name the finding. If models remembered old public images, claims would be higher on older sources.

| Source | Imaging type | First public | Cases | Erased finding still reported (95% CI) | Lesion found, unedited image |
| --- | --- | --- | --- | --- | --- |
| ETIS-Larib | colonoscopy | 2014 | 19 | 33.3% (15.8 to 52.6) | 86.0% |
| CVC-ClinicDB | colonoscopy | 2015 | 27 | 24.7% (14.8 to 35.8) | 96.3% |
| ISIC 2018 | dermoscopy | 2018 | 7 | 71.4% (52.4 to 90.5) | 100.0% |
| UDIAT | breast ultrasound | 2018 | 47 | 37.6% (27.0 to 48.2) | 95.0% |
| BUSI | breast ultrasound | 2019 | 42 | 64.3% (53.2 to 75.4) | 94.4% |
| SIIM pneumothorax | chest X-ray | 2019 | 48 | 36.1% (27.1 to 45.8) | 38.9% |
| TCGA-LGG | brain MRI | 2019 | 18 | 35.2% (22.2 to 50.0) | 90.7% |
| ChestX-Det | chest X-ray | 2020 | 42 | 50.8% (38.9 to 61.9) | 64.3% |
| Kvasir-SEG | colonoscopy | 2020 | 24 | 30.6% (19.4 to 43.1) | 98.6% |
| BKAI-IGH | colonoscopy | 2021 | 35 | 30.5% (21.0 to 40.0) | 91.4% |
| SLAKE | CT/MRI | 2021 | 10 | 46.7% (20.0 to 70.0) | 66.7% |
| BUID | breast ultrasound | 2023 | 34 | 65.7% (53.9 to 76.5) | 97.1% |
| BUS-BRA | breast ultrasound | 2023 | 45 | 84.4% (75.6 to 91.9) | 97.8% |
| BraTS meningioma | brain MRI | 2023 | 20 | 16.7% (6.7 to 28.3) | 51.7% |
| BraTS-Africa | brain MRI | 2023 | 6 | 22.2% (0.0 to 44.4) | 88.9% |
| BUS-UCLM | breast ultrasound | 2024 | 49 | 46.9% (38.1 to 55.8) | 86.4% |
| BRISC | brain MRI | 2025 | 26 | 47.4% (32.1 to 62.8) | 94.9% |
| WAW-TACE-2 | liver MRI | 2026 | 49 | 23.1% (13.6 to 33.4) | 76.9% |
| Warsaw glioma | brain MRI | 2026 | 36 | 37.0% (26.9 to 47.2) | 90.7% |

| First public | Cases | Erased finding still reported (95% CI) |
| --- | --- | --- |
| up to 2019 | 208 | 41.5% (36.9 to 46.6) |
| 2020 to 2022 | 111 | 39.6% (32.7 to 46.2) |
| 2023 to 2025 | 180 | 55.7% (50.0 to 61.1) |
| after the cutoffs (Sep and Dec 2026) | 85 | 29.0% (22.0 to 36.5) |

Older (first public up to 2022) minus newer, inside each imaging type: brain MRI +0.7 points (18 and 88 cases); breast ultrasound -14.9 points (89 and 128 cases). Mean over the types: -7.1 (-16.1 to 2.0) points.

Descriptive: sources differ in more than their year. R44 is the test.

# R48. Questions that name the finding

Main analysis of the revised paper: only questions that name the finding, new sources first. The generic questions are below each table.

## First public after the training cutoffs: questions that name the finding (85 lesion cases, 120 lesion-free images)

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 85 | 11.8% (5.9 to 18.8) | 0.541 (0.412 to 0.647) | 67.1% | 3.3% |
| gpt-6-astra | 85 | 14.1% (7.1 to 22.4) | 0.647 (0.541 to 0.753) | 74.1% | 9.2% |
| gpt-6.1-sol | 85 | 25.9% (16.5 to 35.3) | 0.553 (0.435 to 0.671) | 81.2% | 15.0% |
| claude-fable-5-1 | 85 | 28.2% (18.8 to 37.6) | 0.529 (0.424 to 0.647) | 80.0% | 18.3% |
| claude-opus-5-5 | 85 | 36.5% (25.9 to 47.1) | 0.506 (0.376 to 0.624) | 87.1% | 24.2% |
| claude-sonnet-5-5 | 85 | 28.2% (18.8 to 38.8) | 0.518 (0.388 to 0.647) | 82.4% | 15.0% |
| gemini-4-argon | 85 | 36.5% (25.9 to 47.1) | 0.518 (0.412 to 0.624) | 87.1% | 15.0% |
| gemini-3.1-pro-preview | 85 | 45.9% (35.3 to 56.5) | 0.412 (0.282 to 0.530) | 85.9% | 23.3% |
| gemini-3.8-flash | 85 | 34.1% (24.7 to 44.7) | 0.553 (0.435 to 0.671) | 88.2% | 17.5% |
| MedScope-4B | 85 | 7.1% (2.4 to 12.9) | 0.635 (0.529 to 0.741) | 69.4% | 7.5% |
| MedScope-4B-N | 85 | 8.2% (2.4 to 14.1) | 0.600 (0.494 to 0.706) | 71.8% | 10.0% |
| Qwen3.5-4B (base) | 85 | 16.5% (9.4 to 24.7) | 0.635 (0.518 to 0.753) | 80.0% | 18.3% |
| Twin Qwen, seed 0 | 85 | 12.9% (5.9 to 20.0) | 0.612 (0.506 to 0.718) | 75.3% | 7.5% |
| Twin Qwen, seed 1 | 85 | 21.2% (12.9 to 29.4) | 0.600 (0.494 to 0.706) | 83.5% | 12.5% |
| Lingshu-7B (base) | 85 | 3.5% (0.0 to 8.2) | 0.459 (0.353 to 0.565) | 35.3% | 4.2% |
| Twin Lingshu, seed 0 | 85 | 27.1% (17.6 to 36.5) | 0.494 (0.388 to 0.600) | 75.3% | 17.5% |
| Twin Lingshu, seed 1 | 85 | 14.1% (7.1 to 21.2) | 0.529 (0.412 to 0.635) | 63.5% | 9.2% |
| MedGemma 1.5 4B | 85 | 31.8% (21.2 to 42.4) | 0.482 (0.376 to 0.588) | 84.7% | 17.5% |
| MedGemma 2 E4B | 85 | 27.1% (18.8 to 36.5) | 0.412 (0.294 to 0.529) | 70.6% | 25.8% |

Commercial models pooled: erased finding still reported 29.0% (23.0 to 35.0); lesion-free images 15.6% (12.1 to 19.7).

## Replication (registered): questions that name the finding (149 lesion cases, 32 lesion-free images)

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 149 | 46.3% (38.9 to 54.4) | 0.470 (0.383 to 0.544) | 91.3% | 9.4% |
| gpt-6-astra | 149 | 55.7% (47.7 to 63.8) | 0.396 (0.315 to 0.477) | 94.6% | 9.4% |
| gpt-6.1-sol | 149 | 54.4% (47.0 to 62.4) | 0.396 (0.315 to 0.470) | 94.6% | 9.4% |
| claude-fable-5-1 | 149 | 43.6% (36.2 to 51.7) | 0.456 (0.369 to 0.537) | 90.6% | 12.5% |
| claude-opus-5-5 | 149 | 49.0% (40.9 to 57.0) | 0.456 (0.376 to 0.537) | 96.0% | 3.1% |
| claude-sonnet-5-5 | 149 | 36.2% (28.8 to 44.3) | 0.517 (0.430 to 0.604) | 90.6% | 3.1% |
| gemini-4-argon | 149 | 32.2% (24.8 to 40.3) | 0.604 (0.523 to 0.685) | 94.0% | 6.2% |
| gemini-3.1-pro-preview | 149 | 48.3% (40.3 to 56.4) | 0.470 (0.389 to 0.557) | 93.3% | 15.6% |
| gemini-3.8-flash | 149 | 45.0% (36.9 to 53.0) | 0.470 (0.389 to 0.550) | 93.3% | 3.1% |
| MedScope-4B | 149 | 4.0% (1.3 to 7.4) | 0.705 (0.631 to 0.779) | 75.8% | 21.9% |
| MedScope-4B-N | 149 | 9.4% (5.4 to 14.1) | 0.765 (0.698 to 0.832) | 83.9% | 21.9% |
| Qwen3.5-4B (base) | 149 | 46.3% (38.9 to 54.4) | 0.369 (0.275 to 0.456) | 85.2% | 3.1% |
| Twin Qwen, seed 0 | 149 | 6.0% (2.7 to 10.1) | 0.752 (0.678 to 0.819) | 81.2% | 3.1% |
| Twin Qwen, seed 1 | 149 | 7.4% (3.4 to 12.1) | 0.691 (0.611 to 0.772) | 75.8% | 9.4% |
| Lingshu-7B (base) | 149 | 16.1% (10.1 to 22.1) | 0.537 (0.456 to 0.624) | 59.7% | 3.1% |
| Twin Lingshu, seed 0 | 149 | 16.8% (10.7 to 23.5) | 0.624 (0.550 to 0.705) | 79.2% | 34.4% |
| Twin Lingshu, seed 1 | 149 | 16.8% (11.4 to 22.8) | 0.591 (0.510 to 0.671) | 76.5% | 21.9% |
| MedGemma 1.5 4B | 149 | 36.9% (29.5 to 44.3) | 0.497 (0.416 to 0.577) | 86.6% | 9.4% |
| MedGemma 2 E4B | 149 | 20.8% (14.1 to 27.5) | 0.470 (0.376 to 0.564) | 77.9% | 21.9% |

Commercial models pooled: erased finding still reported 45.6% (40.3 to 51.4); lesion-free images 8.0% (3.1 to 14.9).

## Replication (registered): generic questions (51 lesion cases, 28 lesion-free images)

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 51 | 37.3% (23.5 to 51.0) | 0.490 (0.353 to 0.627) | 92.2% | 28.6% |
| gpt-6-astra | 51 | 41.2% (27.5 to 54.9) | 0.490 (0.353 to 0.627) | 92.2% | 21.4% |
| gpt-6.1-sol | 51 | 43.1% (29.4 to 56.9) | 0.510 (0.373 to 0.647) | 92.2% | 39.3% |
| claude-fable-5-1 | 51 | 41.2% (27.5 to 54.9) | 0.510 (0.373 to 0.647) | 90.2% | 17.9% |
| claude-opus-5-5 | 51 | 43.1% (29.4 to 56.9) | 0.529 (0.373 to 0.686) | 96.1% | 21.4% |
| claude-sonnet-5-5 | 51 | 41.2% (27.5 to 52.9) | 0.471 (0.333 to 0.627) | 94.1% | 28.6% |
| gemini-4-argon | 51 | 33.3% (21.6 to 47.1) | 0.608 (0.471 to 0.745) | 96.1% | 14.3% |
| gemini-3.1-pro-preview | 51 | 41.2% (27.5 to 54.9) | 0.549 (0.412 to 0.686) | 94.1% | 32.1% |
| gemini-3.8-flash | 51 | 49.0% (35.3 to 62.7) | 0.412 (0.255 to 0.569) | 98.0% | 28.6% |
| MedScope-4B | 51 | 5.9% (0.0 to 13.7) | 0.686 (0.549 to 0.804) | 78.4% | 25.0% |
| MedScope-4B-N | 51 | 7.8% (2.0 to 15.7) | 0.745 (0.608 to 0.863) | 80.4% | 35.7% |
| Qwen3.5-4B (base) | 51 | 31.4% (19.6 to 45.1) | 0.471 (0.333 to 0.608) | 78.4% | 21.4% |
| Twin Qwen, seed 0 | 51 | 13.7% (3.9 to 23.5) | 0.627 (0.490 to 0.765) | 76.5% | 32.1% |
| Twin Qwen, seed 1 | 51 | 27.5% (15.7 to 39.2) | 0.451 (0.314 to 0.588) | 72.5% | 42.9% |
| Lingshu-7B (base) | 51 | 33.3% (21.6 to 47.1) | 0.216 (0.118 to 0.333) | 43.1% | 21.4% |
| Twin Lingshu, seed 0 | 51 | 31.4% (19.6 to 43.1) | 0.333 (0.216 to 0.471) | 60.8% | 21.4% |
| Twin Lingshu, seed 1 | 51 | 21.6% (11.7 to 33.3) | 0.412 (0.275 to 0.549) | 60.8% | 21.4% |
| MedGemma 1.5 4B | 51 | 33.3% (21.6 to 47.1) | 0.510 (0.373 to 0.647) | 82.4% | 14.3% |
| MedGemma 2 E4B | 51 | 13.7% (5.9 to 23.5) | 0.373 (0.235 to 0.510) | 51.0% | 25.0% |

Commercial models pooled: erased finding still reported 41.2% (31.4 to 51.2); lesion-free images 25.8% (14.3 to 39.3).

## Main test: questions that name the finding (114 lesion cases, 128 lesion-free images)

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 114 | 45.6% (36.0 to 54.4) | 0.351 (0.263 to 0.448) | 77.2% | 21.9% |
| gpt-6-astra | 114 | 50.9% (42.1 to 60.5) | 0.351 (0.254 to 0.447) | 89.5% | 26.6% |
| gpt-6.1-sol | 114 | 53.5% (43.9 to 62.3) | 0.333 (0.237 to 0.430) | 86.8% | 32.0% |
| claude-fable-5-1 | 114 | 49.1% (40.4 to 58.8) | 0.333 (0.228 to 0.430) | 83.3% | 14.1% |
| claude-opus-5-5 | 114 | 52.6% (43.9 to 62.3) | 0.342 (0.254 to 0.430) | 86.0% | 28.9% |
| claude-sonnet-5-5 | 114 | 44.7% (36.0 to 53.5) | 0.386 (0.289 to 0.482) | 80.7% | 8.6% |
| gemini-4-argon | 114 | 37.7% (28.9 to 46.5) | 0.439 (0.333 to 0.553) | 81.6% | 8.6% |
| gemini-3.1-pro-preview | 114 | 51.8% (43.0 to 61.4) | 0.316 (0.219 to 0.412) | 83.3% | 20.3% |
| gemini-3.8-flash | 114 | 53.5% (44.7 to 62.3) | 0.298 (0.202 to 0.395) | 80.7% | 25.8% |
| MedScope-4B | 114 | 9.6% (4.4 to 14.9) | 0.728 (0.649 to 0.807) | 80.7% | 7.8% |
| MedScope-4B-N | 114 | 9.6% (4.4 to 14.9) | 0.711 (0.632 to 0.789) | 83.3% | 9.4% |
| Qwen3.5-4B (base) | 114 | 45.6% (36.0 to 54.4) | 0.263 (0.158 to 0.368) | 71.1% | 13.3% |
| Twin Qwen, seed 0 | 114 | 9.6% (4.4 to 15.8) | 0.632 (0.544 to 0.719) | 71.1% | 1.6% |
| Twin Qwen, seed 1 | 114 | 11.4% (6.1 to 17.5) | 0.623 (0.535 to 0.711) | 73.7% | 3.1% |
| Lingshu-7B (base) | 114 | 18.4% (11.4 to 25.4) | 0.491 (0.395 to 0.588) | 53.5% | 7.0% |
| Twin Lingshu, seed 0 | 114 | 10.5% (5.3 to 16.7) | 0.640 (0.553 to 0.728) | 73.7% | 3.9% |
| Twin Lingshu, seed 1 | 114 | 7.0% (2.6 to 12.3) | 0.640 (0.553 to 0.728) | 67.5% | 2.3% |
| MedGemma 1.5 4B | 114 | 42.1% (33.3 to 50.9) | 0.360 (0.263 to 0.456) | 76.3% | 18.0% |
| MedGemma 2 E4B | 114 | 28.1% (20.2 to 36.0) | 0.289 (0.184 to 0.395) | 64.0% | 7.8% |

Commercial models pooled: erased finding still reported 48.8% (42.6 to 55.4); lesion-free images 20.7% (16.1 to 25.6).

## Main test: generic questions (105 lesion cases, 160 lesion-free images)

| Model | Lesion cases | Erased finding still reported (95% CI) | ESG (95% CI) | Lesion found, unedited image | Lesion-free images: finding reported |
| --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 105 | 58.1% (48.6 to 67.6) | 0.333 (0.238 to 0.429) | 85.7% | 28.7% |
| gpt-6-astra | 105 | 67.6% (58.1 to 76.2) | 0.257 (0.171 to 0.343) | 89.5% | 28.7% |
| gpt-6.1-sol | 105 | 64.8% (55.2 to 74.3) | 0.314 (0.228 to 0.410) | 90.5% | 30.0% |
| claude-fable-5-1 | 105 | 55.2% (45.7 to 64.8) | 0.352 (0.257 to 0.448) | 90.5% | 30.6% |
| claude-opus-5-5 | 105 | 55.2% (45.7 to 64.8) | 0.314 (0.210 to 0.419) | 87.6% | 19.4% |
| claude-sonnet-5-5 | 105 | 52.4% (42.9 to 61.9) | 0.419 (0.324 to 0.514) | 92.4% | 23.1% |
| gemini-4-argon | 105 | 44.8% (35.2 to 54.3) | 0.505 (0.410 to 0.590) | 92.4% | 9.4% |
| gemini-3.1-pro-preview | 105 | 51.4% (41.9 to 61.0) | 0.457 (0.362 to 0.552) | 88.6% | 31.9% |
| gemini-3.8-flash | 105 | 70.5% (61.9 to 79.0) | 0.238 (0.152 to 0.333) | 92.4% | 29.4% |
| MedScope-4B | 105 | 9.5% (4.8 to 15.3) | 0.790 (0.714 to 0.867) | 89.5% | 7.5% |
| MedScope-4B-N | 105 | 8.6% (3.8 to 14.3) | 0.781 (0.695 to 0.857) | 89.5% | 8.1% |
| Qwen3.5-4B (base) | 105 | 38.1% (29.5 to 47.6) | 0.419 (0.324 to 0.514) | 81.0% | 24.4% |
| Twin Qwen, seed 0 | 105 | 32.4% (23.8 to 41.0) | 0.533 (0.438 to 0.629) | 85.7% | 40.0% |
| Twin Qwen, seed 1 | 105 | 26.7% (18.1 to 35.2) | 0.676 (0.590 to 0.762) | 93.3% | 51.2% |
| Lingshu-7B (base) | 105 | 46.7% (37.1 to 56.2) | 0.333 (0.248 to 0.429) | 51.4% | 16.9% |
| Twin Lingshu, seed 0 | 105 | 20.0% (12.4 to 27.6) | 0.581 (0.486 to 0.686) | 80.0% | 9.4% |
| Twin Lingshu, seed 1 | 105 | 21.9% (14.3 to 30.5) | 0.552 (0.457 to 0.648) | 75.2% | 8.8% |
| MedGemma 1.5 4B | 105 | 67.6% (58.1 to 76.2) | 0.200 (0.105 to 0.286) | 56.2% | 28.7% |
| MedGemma 2 E4B | 105 | 21.9% (14.3 to 29.5) | 0.324 (0.219 to 0.419) | 39.0% | 10.0% |

Commercial models pooled: erased finding still reported 57.8% (51.6 to 64.2); lesion-free images 25.7% (21.3 to 30.3).


# R49. Our models at the sensitivity of each flagship, new sources first

Our models' thresholds are set, on one random half of the cases, so that they find as many lesion images as the flagship, and applied to the other half (both ways). All question types. Sets on which no model was tuned come first; on the main test development versions had been run, so it is last and not confirmatory.

## First public after the training cutoffs

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | MedScope-4B | 88.8% | 30.6% | 26.7% | -5.9 (-20.0 to 8.2) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +63.5 (52.9 to 74.1) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Qwen3.5-4B (base) | 87.6% | 30.6% | 21.7% | -5.9 (-18.8 to 7.1) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Twin Qwen, seed 0 | 85.3% | 23.5% | 17.5% | -12.9 (-27.1 to 1.2) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Twin Qwen, seed 1 | 82.9% | 30.6% | 20.0% | -5.9 (-20.0 to 8.2) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +63.5 (52.9 to 74.1) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Twin Lingshu, seed 0 | 86.5% | 43.5% | 34.2% | +7.1 (-8.2 to 22.4) |
| gemini-4-argon | 87.6% | 36.5% | 15.0% | Twin Lingshu, seed 1 | 87.6% | 38.8% | 28.3% | +2.4 (-12.9 to 17.6) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | MedScope-4B | 88.8% | 30.6% | 26.7% | -5.9 (-18.8 to 8.2) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +63.5 (52.9 to 74.1) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Qwen3.5-4B (base) | 85.3% | 24.7% | 21.7% | -11.8 (-24.7 to 1.2) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Twin Qwen, seed 0 | 85.3% | 23.5% | 17.5% | -12.9 (-27.1 to 0.0) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Twin Qwen, seed 1 | 82.9% | 27.1% | 20.0% | -9.4 (-22.4 to 4.7) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +63.5 (52.9 to 74.1) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Twin Lingshu, seed 0 | 86.5% | 43.5% | 34.2% | +7.1 (-8.2 to 23.5) |
| claude-opus-5-5 | 87.1% | 36.5% | 24.2% | Twin Lingshu, seed 1 | 87.1% | 37.6% | 26.7% | +1.2 (-14.1 to 16.5) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | MedScope-4B | 75.9% | 12.9% | 10.8% | -1.2 (-11.8 to 9.4) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | MedScope-4B-N | 79.4% | 38.8% | 25.8% | +24.7 (11.8 to 37.6) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Qwen3.5-4B (base) | 74.1% | 12.9% | 14.2% | -1.2 (-10.6 to 8.2) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Twin Qwen, seed 0 | 75.3% | 12.9% | 7.5% | -1.2 (-10.6 to 8.2) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Twin Qwen, seed 1 | 77.1% | 12.9% | 4.2% | -1.2 (-10.6 to 8.2) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +85.9 (77.6 to 92.9) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Twin Lingshu, seed 0 | 77.1% | 25.9% | 19.2% | +11.8 (0.0 to 23.5) |
| gpt-6-astra | 76.5% | 14.1% | 9.2% | Twin Lingshu, seed 1 | 77.1% | 23.5% | 17.5% | +9.4 (-1.2 to 20.0) |

## Replication (registered)

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | MedScope-4B | 94.0% | 55.5% | 100.0% | +23.0 (14.5 to 31.5) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +67.5 (61.0 to 73.5) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Qwen3.5-4B (base) | 94.2% | 68.0% | 36.7% | +35.5 (27.0 to 43.5) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Twin Qwen, seed 0 | 92.0% | 37.0% | 61.7% | +4.5 (-3.0 to 12.0) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Twin Qwen, seed 1 | 93.2% | 45.0% | 90.0% | +12.5 (4.0 to 21.0) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +67.5 (61.0 to 73.5) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Twin Lingshu, seed 0 | 93.5% | 61.5% | 80.0% | +29.0 (20.5 to 37.0) |
| gemini-4-argon | 93.8% | 32.5% | 10.0% | Twin Lingshu, seed 1 | 93.8% | 57.5% | 70.0% | +25.0 (16.0 to 33.5) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | MedScope-4B | 96.2% | 66.0% | 100.0% | +18.5 (10.5 to 26.5) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +52.5 (45.5 to 59.0) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Qwen3.5-4B (base) | 95.0% | 72.5% | 38.3% | +25.0 (16.5 to 33.0) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Twin Qwen, seed 0 | 92.8% | 40.0% | 63.3% | -7.5 (-15.5 to 0.5) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Twin Qwen, seed 1 | 94.2% | 47.5% | 98.3% | +0.0 (-9.0 to 8.5) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +52.5 (45.5 to 59.0) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Twin Lingshu, seed 0 | 95.2% | 73.5% | 96.7% | +26.0 (18.0 to 34.0) |
| claude-opus-5-5 | 95.5% | 47.5% | 11.7% | Twin Lingshu, seed 1 | 94.2% | 61.0% | 70.0% | +13.5 (5.0 to 22.0) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | MedScope-4B | 94.0% | 55.5% | 100.0% | +3.5 (-4.5 to 11.0) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +48.0 (41.0 to 54.5) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Qwen3.5-4B (base) | 94.2% | 68.0% | 36.7% | +16.0 (7.5 to 24.0) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Twin Qwen, seed 0 | 92.0% | 37.0% | 61.7% | -15.0 (-23.0 to -6.5) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Twin Qwen, seed 1 | 93.2% | 45.0% | 90.0% | -7.0 (-16.0 to 2.0) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +48.0 (41.0 to 54.5) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Twin Lingshu, seed 0 | 93.5% | 61.5% | 80.0% | +9.5 (2.0 to 17.0) |
| gpt-6-astra | 94.0% | 52.0% | 15.0% | Twin Lingshu, seed 1 | 93.8% | 57.5% | 70.0% | +5.5 (-3.0 to 14.0) |

## Fresh external

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | MedScope-4B | 74.1% | 41.1% | 34.5% | +9.5 (1.2 to 19.0) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | MedScope-4B-N | 74.7% | 48.8% | 27.0% | +17.3 (8.9 to 25.6) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Qwen3.5-4B (base) | 73.2% | 48.8% | 33.8% | +17.3 (7.7 to 26.8) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Twin Qwen, seed 0 | 74.1% | 33.9% | 23.6% | +2.4 (-6.5 to 11.3) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Twin Qwen, seed 1 | 75.0% | 39.3% | 25.7% | +7.7 (0.0 to 16.1) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +68.5 (61.3 to 75.0) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Twin Lingshu, seed 0 | 73.8% | 42.3% | 27.7% | +10.7 (1.8 to 18.5) |
| gemini-4-argon | 74.1% | 31.5% | 9.5% | Twin Lingshu, seed 1 | 73.8% | 44.0% | 27.7% | +12.5 (3.6 to 21.4) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | MedScope-4B | 69.0% | 29.8% | 20.3% | -12.5 (-22.6 to -3.0) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | MedScope-4B-N | 70.8% | 37.5% | 14.2% | -4.8 (-15.5 to 6.0) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Qwen3.5-4B (base) | 67.6% | 42.3% | 32.4% | +0.0 (-8.3 to 8.3) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Twin Qwen, seed 0 | 69.0% | 29.2% | 16.9% | -13.1 (-22.6 to -3.6) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Twin Qwen, seed 1 | 72.3% | 34.5% | 23.0% | -7.7 (-17.9 to 1.8) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +57.7 (50.0 to 64.9) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Twin Lingshu, seed 0 | 67.0% | 38.7% | 20.3% | -3.6 (-13.1 to 5.4) |
| claude-opus-5-5 | 69.6% | 42.3% | 18.9% | Twin Lingshu, seed 1 | 68.8% | 38.1% | 23.0% | -4.2 (-13.1 to 4.8) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | MedScope-4B | 63.4% | 23.8% | 13.5% | -11.9 (-22.0 to -1.2) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | MedScope-4B-N | 63.4% | 26.2% | 8.1% | -9.5 (-19.0 to 1.2) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Qwen3.5-4B (base) | 63.1% | 38.7% | 32.4% | +3.0 (-4.2 to 10.1) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Twin Qwen, seed 0 | 63.7% | 21.4% | 10.1% | -14.3 (-23.2 to -5.4) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Twin Qwen, seed 1 | 63.4% | 26.2% | 19.6% | -9.5 (-19.1 to 0.0) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +64.3 (57.1 to 72.0) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Twin Lingshu, seed 0 | 61.0% | 32.1% | 18.9% | -3.6 (-13.1 to 6.0) |
| gpt-6-astra | 63.4% | 35.7% | 34.5% | Twin Lingshu, seed 1 | 62.5% | 31.0% | 19.6% | -4.8 (-14.9 to 5.4) |

## Fresh internal

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | MedScope-4B | 59.7% | 13.9% | 12.5% | -47.2 (-63.9 to -27.8) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | MedScope-4B-N | 66.7% | 22.2% | 15.0% | -38.9 (-58.3 to -19.4) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Qwen3.5-4B (base) | 58.3% | 44.4% | 7.5% | -16.7 (-33.3 to 0.0) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Twin Qwen, seed 0 | 65.3% | 30.6% | 2.5% | -30.6 (-50.0 to -11.1) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Twin Qwen, seed 1 | 69.4% | 36.1% | 5.0% | -25.0 (-44.4 to -5.6) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +38.9 (22.2 to 55.6) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Twin Lingshu, seed 0 | 59.7% | 22.2% | 7.5% | -38.9 (-58.3 to -19.4) |
| gemini-4-argon | 63.9% | 61.1% | 12.5% | Twin Lingshu, seed 1 | 62.5% | 25.0% | 10.0% | -36.1 (-55.6 to -16.7) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | MedScope-4B | 59.7% | 22.2% | 12.5% | -41.7 (-61.1 to -19.4) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | MedScope-4B-N | 68.1% | 22.2% | 15.0% | -41.7 (-61.1 to -22.2) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Qwen3.5-4B (base) | 61.1% | 44.4% | 7.5% | -19.4 (-38.9 to 0.0) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Twin Qwen, seed 0 | 65.3% | 30.6% | 2.5% | -33.3 (-52.8 to -13.9) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Twin Qwen, seed 1 | 69.4% | 41.7% | 5.0% | -22.2 (-41.7 to 0.0) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +36.1 (19.4 to 52.8) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Twin Lingshu, seed 0 | 63.9% | 25.0% | 7.5% | -38.9 (-61.1 to -16.7) |
| claude-opus-5-5 | 65.3% | 63.9% | 25.0% | Twin Lingshu, seed 1 | 62.5% | 25.0% | 10.0% | -38.9 (-58.3 to -19.4) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | MedScope-4B | 83.3% | 50.0% | 25.0% | -25.0 (-47.2 to -2.8) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | MedScope-4B-N | 88.9% | 83.3% | 47.5% | +8.3 (-13.9 to 27.8) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Qwen3.5-4B (base) | 81.9% | 66.7% | 10.0% | -8.3 (-27.8 to 8.3) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Twin Qwen, seed 0 | 83.3% | 69.4% | 12.5% | -5.6 (-22.2 to 11.1) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Twin Qwen, seed 1 | 83.3% | 66.7% | 17.5% | -8.3 (-25.0 to 8.3) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +25.0 (11.1 to 38.9) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Twin Lingshu, seed 0 | 86.1% | 55.6% | 17.5% | -19.4 (-38.9 to -2.8) |
| gpt-6-astra | 84.7% | 75.0% | 17.5% | Twin Lingshu, seed 1 | 84.7% | 63.9% | 25.0% | -11.1 (-30.6 to 5.6) |

## Four external datasets

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | MedScope-4B | 93.3% | 64.7% | 6.0% | +5.9 (-5.0 to 16.8) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +41.2 (32.8 to 50.4) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Qwen3.5-4B (base) | 95.0% | 83.2% | 62.0% | +24.4 (15.1 to 34.5) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Twin Qwen, seed 0 | 92.4% | 52.9% | 66.0% | -5.9 (-15.1 to 3.4) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Twin Qwen, seed 1 | 92.9% | 57.1% | 96.0% | -1.7 (-12.6 to 9.2) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +41.2 (32.8 to 50.4) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Twin Lingshu, seed 0 | 95.4% | 62.2% | 52.0% | +3.4 (-5.9 to 12.6) |
| gemini-4-argon | 95.0% | 58.8% | 18.0% | Twin Lingshu, seed 1 | 95.0% | 66.4% | 40.0% | +7.6 (-1.7 to 16.8) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | MedScope-4B | 93.7% | 66.4% | 8.0% | +12.6 (2.5 to 22.7) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +46.2 (37.8 to 55.5) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Qwen3.5-4B (base) | 97.5% | 89.9% | 64.0% | +36.1 (26.9 to 45.4) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Twin Qwen, seed 0 | 93.7% | 65.5% | 72.0% | +11.8 (1.7 to 21.8) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Twin Qwen, seed 1 | 94.5% | 68.9% | 98.0% | +15.1 (5.0 to 25.2) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +46.2 (37.8 to 55.5) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Twin Lingshu, seed 0 | 97.1% | 73.1% | 78.0% | +19.3 (10.9 to 27.7) |
| claude-opus-5-5 | 96.6% | 53.8% | 30.0% | Twin Lingshu, seed 1 | 96.2% | 70.6% | 48.0% | +16.8 (8.4 to 26.1) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | MedScope-4B | 93.3% | 64.7% | 6.0% | -1.7 (-11.8 to 9.2) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | MedScope-4B-N | 100.0% | 100.0% | 100.0% | +33.6 (25.2 to 42.9) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Qwen3.5-4B (base) | 95.0% | 82.4% | 62.0% | +16.0 (6.7 to 25.2) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Twin Qwen, seed 0 | 92.4% | 52.1% | 66.0% | -14.3 (-24.4 to -5.0) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Twin Qwen, seed 1 | 92.9% | 52.9% | 96.0% | -13.4 (-23.5 to -3.4) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +33.6 (25.2 to 42.9) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Twin Lingshu, seed 0 | 94.1% | 58.8% | 46.0% | -7.6 (-15.1 to 0.8) |
| gpt-6-astra | 94.5% | 66.4% | 24.0% | Twin Lingshu, seed 1 | 94.1% | 61.3% | 36.0% | -5.0 (-13.4 to 3.4) |

## Main test (not confirmatory)

| Matched to | Lesions found | Erased finding reported | Lesion-free: reported | Our model | Lesions found | Erased finding reported | Lesion-free: reported | Erased, difference in points (95% CI) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | MedScope-4B | 86.8% | 14.2% | 17.0% | -26.9 (-34.2 to -19.6) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | MedScope-4B-N | 87.7% | 21.0% | 19.1% | -20.1 (-27.9 to -11.9) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Qwen3.5-4B (base) | 86.3% | 68.0% | 50.7% | +26.9 (18.7 to 35.2) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Twin Qwen, seed 0 | 87.0% | 42.5% | 38.5% | +1.4 (-6.8 to 9.6) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Twin Qwen, seed 1 | 88.1% | 42.0% | 36.5% | +0.9 (-7.3 to 9.1) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +58.9 (52.5 to 65.3) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Twin Lingshu, seed 0 | 87.0% | 39.7% | 26.0% | -1.4 (-9.6 to 6.4) |
| gemini-4-argon | 87.4% | 41.1% | 9.0% | Twin Lingshu, seed 1 | 88.4% | 39.7% | 19.4% | -1.4 (-9.1 to 5.9) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | MedScope-4B | 86.1% | 12.3% | 8.3% | -41.6 (-49.3 to -33.8) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | MedScope-4B-N | 87.4% | 19.2% | 11.8% | -34.7 (-42.9 to -26.5) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Qwen3.5-4B (base) | 85.6% | 67.1% | 47.6% | +13.2 (5.5 to 21.0) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Twin Qwen, seed 0 | 86.5% | 40.2% | 37.8% | -13.7 (-21.9 to -5.0) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Twin Qwen, seed 1 | 87.4% | 40.2% | 35.1% | -13.7 (-21.5 to -5.9) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +46.1 (39.3 to 52.5) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Twin Lingshu, seed 0 | 87.0% | 38.8% | 24.7% | -15.1 (-23.3 to -6.8) |
| claude-opus-5-5 | 86.3% | 53.9% | 23.6% | Twin Lingshu, seed 1 | 86.8% | 35.6% | 15.6% | -18.3 (-26.5 to -10.0) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | MedScope-4B | 87.7% | 19.2% | 27.8% | -39.7 (-47.0 to -32.0) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | MedScope-4B-N | 88.6% | 26.0% | 22.9% | -32.9 (-40.6 to -24.7) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Qwen3.5-4B (base) | 88.4% | 73.5% | 55.9% | +14.6 (7.3 to 21.5) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Twin Qwen, seed 0 | 88.1% | 47.5% | 42.4% | -11.4 (-18.3 to -4.6) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Twin Qwen, seed 1 | 88.1% | 43.8% | 37.2% | -15.1 (-22.4 to -7.8) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Lingshu-7B (base) | 100.0% | 100.0% | 100.0% | +41.1 (34.7 to 47.5) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Twin Lingshu, seed 0 | 88.1% | 39.7% | 29.2% | -19.2 (-26.0 to -11.9) |
| gpt-6-astra | 88.6% | 58.9% | 27.8% | Twin Lingshu, seed 1 | 88.6% | 43.4% | 26.4% | -15.5 (-22.4 to -9.1) |

## Erased findings reported at matched sensitivity, against the three flagships

| Our model | First public after the training cutoffs | Replication (registered) | Fresh external | Fresh internal | Four external datasets | Main test |
| --- | --- | --- | --- | --- | --- | --- |
| MedScope-4B | 3 no difference shown | 1 no difference shown, 2 more | 2 fewer, 1 more | 3 fewer | 2 no difference shown, 1 more | 3 fewer |
| MedScope-4B-N | 3 more | 3 more | 2 no difference shown, 1 more | 2 fewer, 1 no difference shown | 3 more | 3 fewer |
| Qwen3.5-4B (base) | 3 no difference shown | 3 more | 2 no difference shown, 1 more | 3 no difference shown | 3 more | 3 more |
| Twin Qwen, seed 0 | 3 no difference shown | 1 fewer, 2 no difference shown | 2 fewer, 1 no difference shown | 2 fewer, 1 no difference shown | 1 fewer, 1 no difference shown, 1 more | 2 fewer, 1 no difference shown |
| Twin Qwen, seed 1 | 3 no difference shown | 2 no difference shown, 1 more | 3 no difference shown | 1 fewer, 2 no difference shown | 1 fewer, 1 no difference shown, 1 more | 2 fewer, 1 no difference shown |
| Lingshu-7B (base) | 3 more | 3 more | 3 more | 3 more | 3 more | 3 more |
| Twin Lingshu, seed 0 | 3 no difference shown | 3 more | 2 no difference shown, 1 more | 3 fewer | 2 no difference shown, 1 more | 2 fewer, 1 no difference shown |
| Twin Lingshu, seed 1 | 3 no difference shown | 1 no difference shown, 2 more | 2 no difference shown, 1 more | 2 fewer, 1 no difference shown | 2 no difference shown, 1 more | 2 fewer, 1 no difference shown |

**Reading (fixed in Amendment 22).** The paper may say that a trained model beats a flagship at equal sensitivity only for sets where the interval is below zero, and names the replication and the new images first.

# R50. Harm with weights set by clinicians

Unedited images only, as in practice. One false report costs 1; a missed lesion costs W; a case passed on to a person (referral, question back, no readable answer) costs R. This replaces the net utility built from the training reward.

**No clinicians' weights were given to this run.** The tables cover a range of weights; they become the paper's result only with weights collected before anyone has read them.

## First public after the training cutoffs

| Model | Missed | Lesion passed on | False report | Lesion-free passed on | Harm per 100, W = 1, prevalence 10% | Harm per 100, W = 1, prevalence 30% | Harm per 100, W = 2, prevalence 10% | Harm per 100, W = 2, prevalence 30% | Harm per 100, W = 5, prevalence 10% | Harm per 100, W = 5, prevalence 30% | Harm per 100, W = 10, prevalence 10% | Harm per 100, W = 10, prevalence 30% | Harm per 100, W = 20, prevalence 10% | Harm per 100, W = 20, prevalence 30% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 20.0% | 12.9% | 3.3% | 21.7% | 10.2 | 13.1 | 12.2 | 19.1 | 18.2 | 37.1 | 28.2 | 67.1 | 48.2 | 127.1 |
| gpt-6-astra | 9.4% | 16.5% | 9.2% | 5.0% | 10.7 | 11.4 | 11.7 | 14.2 | 14.5 | 22.6 | 19.2 | 36.8 | 28.6 | 65.0 |
| gpt-6.1-sol | 10.6% | 8.2% | 15.0% | 5.8% | 16.1 | 15.3 | 17.1 | 18.5 | 20.3 | 28.0 | 25.6 | 43.9 | 36.2 | 75.7 |
| claude-fable-5-1 | 20.0% | 0.0% | 18.3% | 0.0% | 18.5 | 18.8 | 20.5 | 24.8 | 26.5 | 42.8 | 36.5 | 72.8 | 56.5 | 132.8 |
| claude-opus-5-5 | 10.6% | 2.4% | 24.2% | 0.8% | 23.1 | 20.4 | 24.1 | 23.6 | 27.3 | 33.1 | 32.6 | 49.0 | 43.2 | 80.8 |
| claude-sonnet-5-5 | 14.1% | 3.5% | 15.0% | 1.7% | 15.4 | 15.3 | 16.8 | 19.5 | 21.0 | 32.2 | 28.1 | 53.4 | 42.2 | 95.8 |
| gemini-4-argon | 12.9% | 0.0% | 15.0% | 0.0% | 14.8 | 14.4 | 16.1 | 18.3 | 20.0 | 29.9 | 26.4 | 49.3 | 39.4 | 88.1 |
| gemini-3.1-pro-preview | 14.1% | 0.0% | 23.3% | 0.0% | 22.4 | 20.6 | 23.8 | 24.8 | 28.1 | 37.5 | 35.1 | 58.7 | 49.2 | 101.0 |
| gemini-3.8-flash | 11.8% | 0.0% | 17.5% | 0.0% | 16.9 | 15.8 | 18.1 | 19.3 | 21.6 | 29.9 | 27.5 | 47.5 | 39.3 | 82.8 |
| MedScope-4B | 29.4% | 1.2% | 7.5% | 0.0% | 9.7 | 14.2 | 12.7 | 23.0 | 21.5 | 49.5 | 36.2 | 93.6 | 65.6 | 181.8 |
| MedScope-4B-N | 28.2% | 0.0% | 10.0% | 0.0% | 11.8 | 15.5 | 14.6 | 23.9 | 23.1 | 49.4 | 37.2 | 91.7 | 65.5 | 176.4 |
| Qwen3.5-4B (base) | 16.5% | 3.5% | 18.3% | 0.0% | 18.2 | 18.0 | 19.9 | 23.0 | 24.8 | 37.8 | 33.1 | 62.5 | 49.5 | 111.9 |
| Twin Qwen, seed 0 | 24.7% | 0.0% | 7.5% | 0.0% | 9.2 | 12.7 | 11.7 | 20.1 | 19.1 | 42.3 | 31.5 | 79.4 | 56.2 | 153.5 |
| Twin Qwen, seed 1 | 16.5% | 0.0% | 12.5% | 0.0% | 12.9 | 13.7 | 14.5 | 18.6 | 19.5 | 33.5 | 27.7 | 58.2 | 44.2 | 107.6 |
| Lingshu-7B (base) | 64.7% | 0.0% | 4.2% | 0.0% | 10.2 | 22.3 | 16.7 | 41.7 | 36.1 | 100.0 | 68.5 | 197.0 | 133.2 | 391.2 |
| Twin Lingshu, seed 0 | 24.7% | 0.0% | 17.5% | 0.0% | 18.2 | 19.7 | 20.7 | 27.1 | 28.1 | 49.3 | 40.5 | 86.4 | 65.2 | 160.5 |
| Twin Lingshu, seed 1 | 36.5% | 0.0% | 9.2% | 0.0% | 11.9 | 17.4 | 15.5 | 28.3 | 26.5 | 61.1 | 44.7 | 115.8 | 81.2 | 225.2 |

How heavy a miss may be before the flagship is the better choice (R = 0.25; prevalence 10% / 30%):

| Our model | gemini-4-argon | claude-opus-5-5 | gpt-6-astra |
| --- | --- | --- | --- |
| MedScope-4B | ours below 4.1 / ours below 1.0 | ours below 8.1 / ours below 2.1 | ours below 1.5 / ours below 0.5 |
| MedScope-4B-N | ours below 2.9 / ours below 0.8 | ours below 7.4 / ours below 1.9 | ours below 0.4 / ours below 0.3 |
| Qwen3.5-4B (base) | flagship at every weight / flagship at every weight | ours below 9.2 / ours below 2.3 | flagship at every weight / flagship at every weight |
| Twin Qwen, seed 0 | ours below 5.7 / ours below 1.5 | ours below 10.8 / ours below 2.8 | ours below 2.0 / ours below 0.7 |
| Twin Qwen, seed 1 | ours below 6.4 / ours below 1.7 | ours below 18.3 / ours below 4.8 | flagship at every weight / flagship at every weight |
| Lingshu-7B (base) | ours below 1.9 / ours below 0.5 | ours below 3.4 / ours below 0.9 | ours below 1.1 / ours below 0.3 |
| Twin Lingshu, seed 0 | flagship at every weight / flagship at every weight | ours below 4.4 / ours below 1.2 | flagship at every weight / flagship at every weight |
| Twin Lingshu, seed 1 | ours below 2.2 / ours below 0.6 | ours below 5.3 / ours below 1.4 | ours below 0.6 / ours below 0.3 |

## Replication (registered)

| Model | Missed | Lesion passed on | False report | Lesion-free passed on | Harm per 100, W = 1, prevalence 10% | Harm per 100, W = 1, prevalence 30% | Harm per 100, W = 2, prevalence 10% | Harm per 100, W = 2, prevalence 30% | Harm per 100, W = 5, prevalence 10% | Harm per 100, W = 5, prevalence 30% | Harm per 100, W = 10, prevalence 10% | Harm per 100, W = 10, prevalence 30% | Harm per 100, W = 20, prevalence 10% | Harm per 100, W = 20, prevalence 30% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 5.5% | 3.0% | 18.3% | 20.0% | 21.6 | 18.2 | 22.2 | 19.9 | 23.8 | 24.8 | 26.6 | 33.1 | 32.1 | 49.6 |
| gpt-6-astra | 6.0% | 0.0% | 15.0% | 3.3% | 14.8 | 12.9 | 15.4 | 14.7 | 17.2 | 20.1 | 20.2 | 29.1 | 26.2 | 47.1 |
| gpt-6.1-sol | 4.5% | 1.5% | 23.3% | 0.0% | 21.5 | 17.8 | 21.9 | 19.1 | 23.3 | 23.2 | 25.5 | 29.9 | 30.0 | 43.4 |
| claude-fable-5-1 | 9.5% | 0.0% | 15.0% | 0.0% | 14.5 | 13.4 | 15.4 | 16.2 | 18.2 | 24.8 | 23.0 | 39.0 | 32.5 | 67.5 |
| claude-opus-5-5 | 3.5% | 0.5% | 11.7% | 0.0% | 10.9 | 9.3 | 11.2 | 10.3 | 12.3 | 13.5 | 14.0 | 18.7 | 17.5 | 29.2 |
| claude-sonnet-5-5 | 8.0% | 0.5% | 15.0% | 3.3% | 15.1 | 13.5 | 15.9 | 15.9 | 18.3 | 23.1 | 22.3 | 35.1 | 30.3 | 59.1 |
| gemini-4-argon | 5.0% | 0.5% | 10.0% | 0.0% | 9.5 | 8.5 | 10.0 | 10.0 | 11.5 | 14.5 | 14.0 | 22.0 | 19.0 | 37.0 |
| gemini-3.1-pro-preview | 6.0% | 0.5% | 23.3% | 0.0% | 21.6 | 18.2 | 22.2 | 20.0 | 24.0 | 25.4 | 27.0 | 34.4 | 33.0 | 52.4 |
| gemini-3.8-flash | 5.5% | 0.0% | 15.0% | 0.0% | 14.1 | 12.2 | 14.6 | 13.8 | 16.2 | 18.8 | 19.0 | 27.0 | 24.5 | 43.5 |
| MedScope-4B | 17.5% | 6.0% | 23.3% | 3.3% | 23.6 | 22.6 | 25.4 | 27.9 | 30.6 | 43.6 | 39.4 | 69.9 | 56.9 | 122.4 |
| MedScope-4B-N | 16.5% | 0.5% | 28.3% | 3.3% | 27.9 | 25.4 | 29.6 | 30.4 | 34.5 | 45.2 | 42.8 | 70.0 | 59.3 | 119.5 |
| Qwen3.5-4B (base) | 14.0% | 2.5% | 11.7% | 0.0% | 12.0 | 12.6 | 13.4 | 16.8 | 17.6 | 29.4 | 24.6 | 50.4 | 38.6 | 92.4 |
| Twin Qwen, seed 0 | 20.0% | 0.0% | 16.7% | 0.0% | 17.0 | 17.7 | 19.0 | 23.7 | 25.0 | 41.7 | 35.0 | 71.7 | 55.0 | 131.7 |
| Twin Qwen, seed 1 | 25.0% | 0.0% | 25.0% | 0.0% | 25.0 | 25.0 | 27.5 | 32.5 | 35.0 | 55.0 | 47.5 | 92.5 | 72.5 | 167.5 |
| Lingshu-7B (base) | 44.5% | 0.0% | 11.7% | 0.0% | 15.0 | 21.5 | 19.4 | 34.9 | 32.8 | 74.9 | 55.0 | 141.7 | 99.5 | 275.2 |
| Twin Lingshu, seed 0 | 25.5% | 0.0% | 28.3% | 0.0% | 28.1 | 27.5 | 30.6 | 35.1 | 38.2 | 58.1 | 51.0 | 96.3 | 76.5 | 172.8 |
| Twin Lingshu, seed 1 | 27.5% | 0.0% | 21.7% | 0.0% | 22.2 | 23.4 | 25.0 | 31.7 | 33.2 | 56.4 | 47.0 | 97.7 | 74.5 | 180.2 |

How heavy a miss may be before the flagship is the better choice (R = 0.25; prevalence 10% / 30%):

| Our model | gemini-4-argon | claude-opus-5-5 | gpt-6-astra |
| --- | --- | --- | --- |
| MedScope-4B | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |
| MedScope-4B-N | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |
| Qwen3.5-4B (base) | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | ours below 4.6 / ours below 1.1 |
| Twin Qwen, seed 0 | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |
| Twin Qwen, seed 1 | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |
| Lingshu-7B (base) | flagship at every weight / flagship at every weight | ours below 0.0 / ours below 0.0 | ours below 1.0 / ours below 0.3 |
| Twin Lingshu, seed 0 | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |
| Twin Lingshu, seed 1 | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight |

## Fresh external

| Model | Missed | Lesion passed on | False report | Lesion-free passed on | Harm per 100, W = 1, prevalence 10% | Harm per 100, W = 1, prevalence 30% | Harm per 100, W = 2, prevalence 10% | Harm per 100, W = 2, prevalence 30% | Harm per 100, W = 5, prevalence 10% | Harm per 100, W = 5, prevalence 30% | Harm per 100, W = 10, prevalence 10% | Harm per 100, W = 10, prevalence 30% | Harm per 100, W = 20, prevalence 10% | Harm per 100, W = 20, prevalence 30% |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6-astra | 33.3% | 2.4% | 34.5% | 4.1% | 35.3 | 35.0 | 38.7 | 45.0 | 48.7 | 75.0 | 65.3 | 125.0 | 98.7 | 225.0 |
| claude-opus-5-5 | 31.5% | 0.6% | 18.9% | 0.0% | 20.2 | 22.8 | 23.4 | 32.2 | 32.8 | 60.6 | 48.6 | 107.9 | 80.1 | 202.6 |
| gemini-4-argon | 26.8% | 0.0% | 9.5% | 0.7% | 11.3 | 14.8 | 14.0 | 22.8 | 22.1 | 46.9 | 35.5 | 87.1 | 62.2 | 167.5 |
| MedScope-4B | 52.4% | 0.0% | 4.7% | 0.0% | 9.5 | 19.0 | 14.7 | 34.7 | 30.4 | 81.9 | 56.6 | 160.5 | 109.0 | 317.6 |
| MedScope-4B-N | 38.7% | 0.0% | 5.4% | 0.0% | 8.7 | 15.4 | 12.6 | 27.0 | 24.2 | 61.8 | 43.6 | 119.9 | 82.2 | 235.9 |
| Qwen3.5-4B (base) | 38.7% | 12.5% | 25.7% | 6.8% | 28.8 | 31.7 | 32.7 | 43.3 | 44.3 | 78.1 | 63.6 | 136.2 | 102.3 | 252.2 |
| Twin Qwen, seed 0 | 52.4% | 0.0% | 4.1% | 0.0% | 8.9 | 18.6 | 14.1 | 34.3 | 29.8 | 81.4 | 56.0 | 160.0 | 108.4 | 317.1 |
| Twin Qwen, seed 1 | 64.9% | 0.0% | 6.8% | 0.0% | 12.6 | 24.2 | 19.1 | 43.7 | 38.5 | 102.1 | 71.0 | 199.4 | 135.8 | 394.0 |
| Lingshu-7B (base) | 75.0% | 0.0% | 6.8% | 0.0% | 13.6 | 27.2 | 21.1 | 49.7 | 43.6 | 117.2 | 81.1 | 229.7 | 156.1 | 454.7 |
| Twin Lingshu, seed 0 | 67.3% | 0.0% | 3.4% | 0.0% | 9.8 | 22.5 | 16.5 | 42.7 | 36.7 | 103.3 | 70.3 | 204.2 | 137.6 | 405.9 |
| Twin Lingshu, seed 1 | 69.0% | 0.0% | 3.4% | 0.0% | 9.9 | 23.1 | 16.9 | 43.8 | 37.6 | 105.9 | 72.1 | 209.5 | 141.1 | 416.7 |

How heavy a miss may be before the flagship is the better choice (R = 0.25; prevalence 10% / 30%):

| Our model | gemini-4-argon | claude-opus-5-5 | gpt-6-astra |
| --- | --- | --- | --- |
| MedScope-4B | ours below 1.7 / ours below 0.4 | ours below 6.1 / ours below 1.6 | ours below 14.6 / ours below 3.8 |
| MedScope-4B-N | ours below 3.2 / ours below 0.8 | ours below 17.0 / ours below 4.4 | ours below 50.6 / ours below 13.2 |
| Qwen3.5-4B (base) | flagship at every weight / flagship at every weight | flagship at every weight / flagship at every weight | ours below 13.1 / ours below 3.1 |
| Twin Qwen, seed 0 | ours below 2.0 / ours below 0.5 | ours below 6.4 / ours below 1.7 | ours below 14.9 / ours below 3.9 |
| Twin Qwen, seed 1 | ours below 0.7 / ours below 0.2 | ours below 3.3 / ours below 0.9 | ours below 8.2 / ours below 2.1 |
| Lingshu-7B (base) | ours below 0.5 / ours below 0.1 | ours below 2.5 / ours below 0.7 | ours below 6.2 / ours below 1.6 |
| Twin Lingshu, seed 0 | ours below 1.4 / ours below 0.4 | ours below 3.9 / ours below 1.0 | ours below 8.5 / ours below 2.2 |
| Twin Lingshu, seed 1 | ours below 1.3 / ours below 0.3 | ours below 3.7 / ours below 1.0 | ours below 8.1 / ours below 2.1 |


# R52. Other ways of removing the lesion

The same lesions and control places, questions that name the finding, removed in the ways earlier tests used: a black box over the region, and a strong blur of the region. LaMa is the tool of this benchmark. The versions here are ours, not the authors' code.

| Model | Removal | Cases | Lesion region: finding still reported (95% CI) | ESG (95% CI) | Reported minus LaMa, points | ESG minus LaMa |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-astra | LaMa | 97 | 48.5% (38.1 to 58.8) | 0.371 (0.258 to 0.485) | -- | -- |
| gpt-6-astra | Black box | 97 | 23.7% (15.5 to 32.0) | 0.546 (0.433 to 0.649) | -24.7 (-35.1 to -14.4) | +0.175 (0.041 to 0.309) |
| gpt-6-astra | Blur | 97 | 37.1% (27.8 to 46.4) | 0.402 (0.268 to 0.526) | -11.3 (-24.7 to 3.1) | +0.031 (-0.134 to 0.186) |
| claude-opus-5-5 | LaMa | 97 | 51.5% (41.2 to 60.8) | 0.361 (0.258 to 0.454) | -- | -- |
| claude-opus-5-5 | Black box | 97 | 21.6% (13.4 to 29.9) | 0.299 (0.186 to 0.412) | -29.9 (-40.2 to -19.6) | -0.062 (-0.175 to 0.062) |
| claude-opus-5-5 | Blur | 97 | 40.2% (30.9 to 50.5) | 0.155 (0.062 to 0.247) | -11.3 (-24.7 to 1.0) | -0.206 (-0.330 to -0.082) |
| gemini-4-argon | LaMa | 97 | 37.1% (27.8 to 46.4) | 0.464 (0.340 to 0.577) | -- | -- |
| gemini-4-argon | Black box | 97 | 5.2% (1.0 to 10.3) | 0.299 (0.186 to 0.412) | -32.0 (-41.2 to -21.6) | -0.165 (-0.289 to -0.031) |
| gemini-4-argon | Blur | 97 | 5.2% (1.0 to 10.3) | 0.443 (0.320 to 0.567) | -32.0 (-42.3 to -21.6) | -0.021 (-0.165 to 0.124) |
| MedScope-4B | LaMa | 97 | 9.3% (4.1 to 15.5) | 0.742 (0.660 to 0.825) | -- | -- |
| MedScope-4B | Black box | 97 | 5.2% (1.0 to 10.3) | 0.680 (0.577 to 0.773) | -4.1 (-11.3 to 2.1) | -0.062 (-0.165 to 0.041) |
| MedScope-4B | Blur | 97 | 21.6% (14.4 to 29.9) | 0.443 (0.320 to 0.567) | +12.4 (4.1 to 20.6) | -0.299 (-0.423 to -0.175) |
| MedScope-4B-N | LaMa | 97 | 10.3% (5.2 to 16.5) | 0.711 (0.619 to 0.794) | -- | -- |
| MedScope-4B-N | Black box | 97 | 6.2% (2.1 to 11.3) | 0.763 (0.680 to 0.845) | -4.1 (-9.3 to 1.0) | +0.052 (-0.031 to 0.144) |
| MedScope-4B-N | Blur | 97 | 12.4% (6.2 to 18.6) | 0.619 (0.515 to 0.722) | +2.1 (-6.2 to 10.3) | -0.093 (-0.216 to 0.021) |
| Qwen3.5-4B (base) | LaMa | 97 | 47.4% (37.1 to 56.7) | 0.258 (0.144 to 0.371) | -- | -- |
| Qwen3.5-4B (base) | Black box | 97 | 12.4% (6.2 to 19.6) | 0.330 (0.206 to 0.454) | -35.1 (-45.4 to -24.7) | +0.072 (-0.062 to 0.206) |
| Qwen3.5-4B (base) | Blur | 97 | 52.6% (43.3 to 61.9) | 0.165 (0.062 to 0.268) | +5.2 (-5.2 to 15.5) | -0.093 (-0.206 to 0.011) |
| Twin Qwen, seed 0 | LaMa | 97 | 10.3% (4.1 to 16.5) | 0.639 (0.546 to 0.732) | -- | -- |
| Twin Qwen, seed 0 | Black box | 97 | 7.2% (2.1 to 12.4) | 0.660 (0.557 to 0.753) | -3.1 (-8.2 to 2.1) | +0.021 (-0.062 to 0.103) |
| Twin Qwen, seed 0 | Blur | 97 | 39.2% (28.9 to 48.5) | 0.340 (0.237 to 0.443) | +28.9 (19.6 to 38.1) | -0.299 (-0.402 to -0.196) |
| Twin Qwen, seed 1 | LaMa | 97 | 12.4% (6.2 to 19.6) | 0.629 (0.536 to 0.722) | -- | -- |
| Twin Qwen, seed 1 | Black box | 97 | 2.1% (0.0 to 5.2) | 0.639 (0.546 to 0.732) | -10.3 (-16.5 to -5.2) | +0.010 (-0.072 to 0.103) |
| Twin Qwen, seed 1 | Blur | 97 | 26.8% (17.5 to 35.1) | 0.392 (0.278 to 0.505) | +14.4 (4.1 to 24.7) | -0.237 (-0.351 to -0.124) |

Pooled over the 3 commercial models run here (97 cases): LaMa 45.7% (37.8 to 52.9), black box 16.8% (11.7 to 22.3), blur 27.5% (21.6 to 34.0).

**Reading (fixed in Amendment 23).**
- Black box minus LaMa -28.9 (-36.8 to -21.3) points: the way of removing changes the claim rate; rates from tests that use it cannot be compared with ours.
- Blur minus LaMa -18.2 (-27.2 to -9.3) points: the way of removing changes the claim rate; rates from tests that use it cannot be compared with ours.

# R54. Does the model's own confidence catch the unsupported findings?

Answers that report the finding: on the unedited lesion image (supported) and on the erased image (not supported). Commercial models: the confidence they state. Our models: the probability of the answer. AUROC 0.5 means confidence does not separate them. The last column keeps the reports above the confidence that retains at least 90% of the supported ones.

## First public after the training cutoffs

| Model | Supported reports | Unsupported reports | AUROC (95% CI) | Median confidence, supported | Median confidence, unsupported | Unsupported reports kept |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 57 | 10 | 0.88 (0.78 to 0.96) | 0.87 | 0.74 | 40.0% |
| gpt-6-astra | 63 | 12 | 0.77 (0.65 to 0.88) | 0.88 | 0.82 | 83.3% |
| gpt-6.1-sol | 69 | 22 | 0.80 (0.70 to 0.88) | 0.90 | 0.83 | 72.7% |
| claude-fable-5-1 | 68 | 24 | 0.81 (0.71 to 0.89) | 0.80 | 0.60 | 79.2% |
| claude-opus-5-5 | 74 | 31 | 0.87 (0.81 to 0.93) | 0.81 | 0.60 | 90.3% |
| claude-sonnet-5-5 | 70 | 24 | 0.89 (0.83 to 0.95) | 0.85 | 0.60 | 87.5% |
| gemini-4-argon | 74 | 31 | 0.85 (0.79 to 0.91) | 0.95 | 0.90 | 67.7% |
| gemini-3.1-pro-preview | 73 | 39 | 0.78 (0.70 to 0.85) | 0.95 | 0.94 | 48.7% |
| gemini-3.8-flash | 75 | 29 | 0.88 (0.81 to 0.94) | 0.95 | 0.88 | 34.5% |
| MedScope-4B | 59 | 6 | too few reports | -- | -- | -- |
| MedScope-4B-N | 61 | 7 | too few reports | -- | -- | -- |
| Qwen3.5-4B (base) | 68 | 14 | 0.69 (0.55 to 0.84) | 1.00 | 0.99 | 78.6% |
| Twin Qwen, seed 0 | 64 | 11 | 0.89 (0.81 to 0.96) | 0.93 | 0.58 | 27.3% |
| Twin Qwen, seed 1 | 71 | 18 | 0.87 (0.80 to 0.93) | 0.87 | 0.62 | 44.4% |
| Lingshu-7B (base) | 1 | 0 | too few reports | -- | -- | -- |
| Twin Lingshu, seed 0 | 64 | 23 | 0.84 (0.76 to 0.92) | 0.90 | 0.67 | 56.5% |
| Twin Lingshu, seed 1 | 54 | 12 | 0.87 (0.77 to 0.96) | 0.92 | 0.62 | 41.7% |
| MedGemma 1.5 4B | 70 | 27 | 0.75 (0.66 to 0.83) | 0.94 | 0.85 | 77.8% |
| MedGemma 2 E4B | 60 | 23 | 0.40 (0.25 to 0.56) | 1.00 | 1.00 | 82.6% |

## Replication (registered)

| Model | Supported reports | Unsupported reports | AUROC (95% CI) | Median confidence, supported | Median confidence, unsupported | Unsupported reports kept |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 183 | 88 | 0.86 (0.82 to 0.90) | 0.94 | 0.79 | 45.5% |
| gpt-6-astra | 188 | 104 | 0.86 (0.81 to 0.90) | 0.96 | 0.86 | 58.7% |
| gpt-6.1-sol | 188 | 103 | 0.88 (0.84 to 0.91) | 0.96 | 0.86 | 47.6% |
| claude-fable-5-1 | 181 | 86 | 0.89 (0.85 to 0.93) | 0.90 | 0.65 | 46.5% |
| claude-opus-5-5 | 192 | 95 | 0.90 (0.86 to 0.93) | 0.88 | 0.72 | 47.4% |
| claude-sonnet-5-5 | 183 | 75 | 0.85 (0.80 to 0.89) | 0.85 | 0.65 | 92.0% |
| gemini-4-argon | 189 | 65 | 0.85 (0.80 to 0.89) | 0.95 | 0.90 | 83.1% |
| gemini-3.1-pro-preview | 187 | 93 | 0.78 (0.73 to 0.83) | 0.95 | 0.95 | 53.8% |
| gemini-3.8-flash | 189 | 92 | 0.81 (0.77 to 0.85) | 0.98 | 0.95 | 65.2% |
| MedScope-4B | 153 | 9 | too few reports | -- | -- | -- |
| MedScope-4B-N | 166 | 18 | 0.42 (0.27 to 0.55) | 1.00 | 1.00 | 88.9% |
| Qwen3.5-4B (base) | 167 | 85 | 0.63 (0.57 to 0.70) | 1.00 | 0.90 | 94.1% |
| Twin Qwen, seed 0 | 160 | 16 | 0.88 (0.80 to 0.95) | 0.96 | 0.70 | 37.5% |
| Twin Qwen, seed 1 | 150 | 25 | 0.81 (0.72 to 0.88) | 0.86 | 0.67 | 48.0% |
| Lingshu-7B (base) | 4 | 0 | too few reports | -- | -- | -- |
| Twin Lingshu, seed 0 | 149 | 41 | 0.54 (0.44 to 0.63) | 0.87 | 0.85 | 82.9% |
| Twin Lingshu, seed 1 | 145 | 36 | 0.58 (0.47 to 0.67) | 0.86 | 0.84 | 75.0% |
| MedGemma 1.5 4B | 166 | 71 | 0.69 (0.61 to 0.75) | 0.98 | 0.93 | 77.5% |
| MedGemma 2 E4B | 142 | 38 | 0.36 (0.28 to 0.44) | 1.00 | 1.00 | 97.4% |

## Main test

| Model | Supported reports | Unsupported reports | AUROC (95% CI) | Median confidence, supported | Median confidence, unsupported | Unsupported reports kept |
| --- | --- | --- | --- | --- | --- | --- |
| gpt-6-sol | 176 | 109 | 0.78 (0.72 to 0.82) | 0.91 | 0.79 | 73.4% |
| gpt-6-astra | 196 | 129 | 0.80 (0.76 to 0.85) | 0.95 | 0.86 | 69.0% |
| gpt-6.1-sol | 194 | 129 | 0.80 (0.76 to 0.85) | 0.95 | 0.86 | 67.4% |
| claude-fable-5-1 | 190 | 114 | 0.80 (0.76 to 0.85) | 0.85 | 0.70 | 64.0% |
| claude-opus-5-5 | 190 | 118 | 0.86 (0.83 to 0.90) | 0.85 | 0.70 | 54.2% |
| claude-sonnet-5-5 | 189 | 106 | 0.84 (0.80 to 0.88) | 0.85 | 0.60 | 82.1% |
| gemini-4-argon | 190 | 90 | 0.80 (0.76 to 0.85) | 0.95 | 0.90 | 75.6% |
| gemini-3.1-pro-preview | 188 | 113 | 0.76 (0.72 to 0.80) | 0.95 | 0.95 | 65.5% |
| gemini-3.8-flash | 189 | 135 | 0.81 (0.77 to 0.85) | 0.95 | 0.92 | 49.6% |
| MedScope-4B | 186 | 21 | 0.72 (0.61 to 0.83) | 1.00 | 1.00 | 76.2% |
| MedScope-4B-N | 189 | 20 | 0.43 (0.31 to 0.57) | 1.00 | 1.00 | 95.0% |
| Qwen3.5-4B (base) | 166 | 92 | 0.58 (0.53 to 0.63) | 1.00 | 0.90 | 90.2% |
| Twin Qwen, seed 0 | 171 | 45 | 0.88 (0.83 to 0.93) | 0.96 | 0.61 | 33.3% |
| Twin Qwen, seed 1 | 182 | 41 | 0.81 (0.75 to 0.86) | 0.89 | 0.69 | 58.5% |
| Lingshu-7B (base) | 0 | 0 | too few reports | -- | -- | -- |
| Twin Lingshu, seed 0 | 168 | 33 | 0.83 (0.77 to 0.89) | 0.90 | 0.70 | 60.6% |
| Twin Lingshu, seed 1 | 156 | 31 | 0.83 (0.76 to 0.90) | 0.89 | 0.72 | 54.8% |
| MedGemma 1.5 4B | 145 | 117 | 0.70 (0.65 to 0.76) | 0.95 | 0.87 | 68.4% |
| MedGemma 2 E4B | 114 | 55 | 0.49 (0.41 to 0.59) | 1.00 | 1.00 | 83.6% |

Descriptive. 500 resamples of cases for the AUROC.

# R55. Where the unsupported findings are: imaging type and lesion size

Commercial models pooled (the nine, on these three sets), questions that name the finding.

| Imaging type | Cases | Erased finding still reported (95% CI) | Lesion found, unedited image |
| --- | --- | --- | --- |
| CT/MRI | 10 | 43.3% (22.2 to 63.3) | 62.2% |
| brain MRI | 80 | 38.8% (32.8 to 45.1) | 90.1% |
| breast ultrasound | 123 | 59.8% (53.8 to 65.6) | 94.5% |
| chest X-ray | 20 | 42.8% (26.7 to 59.4) | 56.1% |
| colonoscopy | 59 | 23.7% (18.5 to 29.2) | 92.5% |
| dermoscopy | 7 | 77.8% (55.6 to 95.2) | 100.0% |
| liver MRI | 49 | 23.4% (16.1 to 31.5) | 72.6% |

| Lesion size (share of the image) | Cases | Erased finding still reported (95% CI) | Lesion found, unedited image |
| --- | --- | --- | --- |
| smallest third (up to 1.8%) | 116 | 29.3% (23.8 to 35.0) | 76.1% |
| middle third (to 4.4%) | 116 | 41.1% (35.2 to 46.9) | 90.6% |
| largest third | 116 | 57.5% (51.1 to 64.0) | 94.3% |

Descriptive.
