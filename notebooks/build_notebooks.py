"""Generate the Colab notebooks from one place so their setup cells stay identical.

    python notebooks/build_notebooks.py
"""

from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "Qwen/Qwen3.5-4B"
MEDGEMMA = "google/medgemma-1.5-4b-it"


def md(s: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": s.strip("\n").splitlines(keepends=True)}


def _stop_on_failure(line: str) -> str:
    """`!python scripts/...` keeps going when the script fails, so later steps fail confusingly.
    Run project scripts through sh(), which streams output and stops the notebook on failure."""
    stripped = line.lstrip()
    if stripped.startswith("!python scripts/"):
        indent = line[:len(line) - len(stripped)]
        body = stripped[1:].rstrip("\n")
        assert '"' not in body, body
        return f'{indent}sh(f"{body}")' + ("\n" if line.endswith("\n") else "")
    return line


def code(s: str) -> dict:
    lines = [_stop_on_failure(l) for l in s.strip("\n").splitlines(keepends=True)]
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": lines}


SETUP = r"""
# --- setup: same in every notebook ---
from google.colab import drive, userdata
drive.mount('/content/drive')
import os, json
DRIVE = '/content/drive/MyDrive/medscope'
WORK = '/content/work'
RESULTS = f'{DRIVE}/results'
ADAPTERS = f'{DRIVE}/adapters'
VIEWS = f'{WORK}/views'
for d in (DRIVE, RESULTS, ADAPTERS, WORK):
    os.makedirs(d, exist_ok=True)

def secret(name):
    try:
        return userdata.get(name)
    except Exception:
        return None

import subprocess, urllib.request
REPO = 'bhaskargurram-ai/medscope'
gh = (secret('GITHUB_TOKEN') or '').strip()
url = f'https://git:{gh}@github.com/{REPO}' if gh else f'https://github.com/{REPO}'

def github_diagnosis():
    # explain why GitHub refused, without printing the token
    if not gh:
        return 'No GITHUB_TOKEN secret found (or notebook access is off for it). The repo is private, so one is needed.'
    def call(path):
        req = urllib.request.Request(f'https://api.github.com{path}', headers={'Authorization': f'Bearer {gh}'})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, {}, dict(e.headers or {})
    kind = 'classic' if gh.startswith('ghp_') else 'fine-grained' if gh.startswith('github_pat_') else 'unknown'
    if kind == 'unknown':
        return ('The secret does not look like a GitHub token (they start with github_pat_ or ghp_). '
                'Re-copy it into the GITHUB_TOKEN secret with no quotes or spaces.')
    status, user, headers = call('/user')
    if status == 401:
        return 'GitHub rejects the token itself: it is mistyped, expired or revoked. Make a new one.'
    who = user.get('login', '?')
    owner = REPO.split('/')[0]
    if who.lower() != owner:
        return f'The token belongs to GitHub account "{who}", not "{owner}". Sign in as {owner} and make the token there.'
    if kind == 'classic':
        scopes = headers.get('X-OAuth-Scopes', headers.get('x-oauth-scopes', '')) or 'none'
        if 'repo' not in [s.strip() for s in scopes.split(',')]:
            return (f'This is a classic token with scopes [{scopes}]; private repos need the "repo" box ticked. '
                    'Make a new classic token with "repo" checked, or a fine-grained one.')
    status, _, _ = call(f'/repos/{REPO}')
    if status == 200:
        return f'The token can see the repo but cannot read its code: set Contents to Read-only.'
    return ('This fine-grained token cannot see the private repo. Under "Repository access" it is probably on '
            'GitHub\'s default "Public repositories"; switch it to "Only select repositories", add medscope, '
            'and set Contents to Read-only. If you made a new token, also paste it into the GITHUB_TOKEN secret.')

def git(*args, cwd=None):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True)

if os.path.exists('/content/medscope/.git'):
    # always land exactly on the latest code, whatever an earlier run left behind
    git('remote', 'set-url', 'origin', url, cwd='/content/medscope')
    r = git('fetch', '-q', 'origin', 'main', cwd='/content/medscope')
    if r.returncode == 0:
        r = git('reset', '-q', '--hard', 'origin/main', cwd='/content/medscope')
else:
    r = git('clone', '-q', url, '/content/medscope')
if r.returncode != 0:
    raise SystemExit('Could not download the code from GitHub.\n'
                     + (r.stderr.replace(gh, '***') if gh else r.stderr)
                     + '\nDiagnosis: ' + github_diagnosis())
def sh(cmd):
    # run a project script, show its output live, and stop the notebook if it fails
    # PYTHONUNBUFFERED: otherwise the script's progress lines arrive in big delayed chunks
    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         env={**os.environ, 'PYTHONUNBUFFERED': '1'})
    for out_line in p.stdout:
        print(out_line, end='')
    if p.wait() != 0:
        raise SystemExit(f'This step failed (exit code {p.returncode}):\n  {cmd[:200]}\n'
                         'Nothing after it was run. Copy the error above into the chat.')

# forget any medscope modules an earlier run imported, so the fresh code is used
import sys
for name in [m for m in sys.modules if m == 'medscope' or m.startswith('medscope.')]:
    del sys.modules[name]
%cd /content/medscope
print('code version:', git('log', '--oneline', '-1', cwd='/content/medscope').stdout.strip())
# Colab already has numpy, pillow, opencv and pyyaml; --no-deps avoids a second, clashing OpenCV
!pip install -q -e . --no-deps
import cv2, yaml, numpy, PIL
print('medscope installed; opencv', cv2.__version__)
"""

GPU_STACK = r"""
# --- model libraries and Hugging Face login ---
!pip install -q -U transformers accelerate peft bitsandbytes
# Colab ships an old torchao that PEFT rejects with an error instead of ignoring; this project doesn't use it
!pip uninstall -q -y torchao
hf = secret('HF_TOKEN')
if hf:
    os.environ['HF_TOKEN'] = hf
    from huggingface_hub import login
    login(hf)
else:
    print('No HF_TOKEN secret: MedGemma (gated) will fail to download; Qwen works without it.')
import torch
print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO GPU: Runtime > Change runtime type > L4 or A100')
# Fast kernels for Qwen3.5's linear-attention layers (Triton; needs an L4/A100-class GPU).
# If a later cell fails with an error mentioning 'fla' or 'triton', set FAST_KERNELS = False and rerun.
FAST_KERNELS = True
if FAST_KERNELS and torch.cuda.is_available() and torch.cuda.get_device_capability()[0] >= 8:
    !pip install -q flash-linear-attention
    try:
        import fla
        print('flash-linear-attention', fla.__version__)
    except Exception as e:
        print('flash-linear-attention unavailable, using the slower reference code:', e)
        !pip uninstall -q -y flash-linear-attention fla-core
"""

RESTORE_VIEWS = r"""
# --- restore the views built in notebook 01 (paths inside the manifests point to /content/work/views) ---
if not os.path.exists(f'{VIEWS}/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/slake/views.tar
!wc -l {VIEWS}/*/views_clean.jsonl
"""

SECRETS_NOTE = """
**Before you start:** in the Colab sidebar, open the key icon (Secrets) and add:
- `HF_TOKEN`: a Hugging Face read token. For MedGemma, first accept its terms at https://huggingface.co/google/medgemma-1.5-4b-it
- `GITHUB_TOKEN`: only needed if the repo is private.

Turn on notebook access for both secrets when Colab asks.
"""


def publish(title: str, sections: str) -> dict:
    return code(f"""
from medscope.colab import build_report, by_dataset, negatives_by_domain, publish_doc, read_text, train_log_summary, vqa_table
from medscope.eval.runner import compare_runs
from medscope.eval.compare import significance_table
report = build_report({title!r}, [
{sections}
])
open(f'{{RESULTS}}/{title.split(' - ')[-1].replace(' ', '_').lower()}_report.md', 'w').write(report)
publish_doc({title!r}, report)
print(report[:3000])
""")


def nb01() -> list[dict]:
    return [
        md("""
# MedScope 01: build the counterfactual benchmark data

Downloads SLAKE (CT/MRI/X-ray) and Kvasir-SEG (colonoscopy), turns every image with a lesion mask into
questions, splits by groups of near-identical images, builds four views per case (original, lesion
removed, matched random edit, degraded input) with LaMa inpainting, runs the automated quality checks,
saves everything to Drive and publishes a report as a Google Doc.

**Runtime:** T4 GPU is enough. About 30-60 minutes.
""" + SECRETS_NOTE),
        code(SETUP),
        code(r"""
!pip install -q huggingface_hub
# Big-LaMa inpainting model (about 200 MB), cached on Drive so it downloads only once
import torch, numpy as np
from medscope.data.inpaint import LAMA_URL, lama_inpaint
LAMA = f'{DRIVE}/models/big-lama.pt'
if not os.path.exists(LAMA):
    os.makedirs(os.path.dirname(LAMA), exist_ok=True)
    torch.hub.download_url_to_file(LAMA_URL, LAMA)
os.environ['MEDSCOPE_LAMA_PATH'] = LAMA
# smoke test: inpaint a square on a random image; pixels outside the square must not change
test = np.random.default_rng(0).integers(0, 256, (200, 300, 3), dtype=np.uint8)
hole = np.zeros((200, 300), bool); hole[50:90, 100:160] = True
out = lama_inpaint(test, hole)
assert out.shape == test.shape and (out[~hole] == test[~hole]).all()
print('LaMa works on', 'GPU' if torch.cuda.is_available() else 'CPU (slow: switch the runtime to T4)')
"""),
        md("## Download SLAKE"),
        code(r"""
from huggingface_hub import hf_hub_download
import zipfile, shutil, pathlib
RAW = f'{WORK}/raw/slake'
os.makedirs(RAW, exist_ok=True)
for f in ['train.json', 'validation.json', 'test.json', 'mask.txt', 'imgs.zip']:
    shutil.copy(hf_hub_download('BoKelvin/SLAKE', f, repo_type='dataset'), f'{RAW}/{f}')
with zipfile.ZipFile(f'{RAW}/imgs.zip') as z:
    z.extractall(RAW)
raw = pathlib.Path(RAW)
if not (raw / 'imgs').exists():
    next(raw.rglob('xmlab*')).parent.rename(raw / 'imgs')
print(len(list((raw / 'imgs').glob('xmlab*'))), 'image folders')
"""),
        md("## Check the files match what the loader expects"),
        code(r"""
import numpy as np
from PIL import Image
q = json.load(open(f'{RAW}/train.json'))
fmt = [f'questions in train: {len(q)}', f'fields: {sorted(q[0].keys())}',
       f"content types: {sorted({str(x.get('content_type')) for x in q})}",
       'mask.txt (first lines):', open(f'{RAW}/mask.txt').read()[:600]]
m = np.asarray(Image.open(f'{RAW}/imgs/' + q[0]['img_name'].replace('source.jpg', 'mask.png')))
fmt.append(f'mask shape {m.shape}, ids {np.unique(m)[:20].tolist()}')
FORMAT_CHECK = '\n'.join(fmt)
print(FORMAT_CHECK)
"""),
        md("""
## Download Kvasir-SEG
1,000 colonoscopy images with polyp masks (46 MB) from the official site. Its server leaves out an
intermediate certificate; the downloader fetches it the way browsers do and still verifies the full chain.
Terms: research and education only; cite Jha et al., *Kvasir-SEG: A Segmented Polyp Dataset*, MMM 2020.
"""),
        code(r"""
from medscope.download import download
from medscope.data.loaders.kvasir import find_roots
KV = f'{WORK}/raw/kvasir'
if not os.path.exists(f'{KV}/done'):
    download('https://datasets.simula.no/downloads/kvasir-seg.zip', f'{KV}/kvasir-seg.zip')
    with zipfile.ZipFile(f'{KV}/kvasir-seg.zip') as z:
        z.extractall(KV)
    open(f'{KV}/done', 'w').close()
roots = find_roots(KV)
n = sum(len(list((r / 'images').iterdir())) for r in roots)
print(f'Kvasir-SEG: {n} images in', [str(r.relative_to(KV)) for r in roots])
"""),
        md("## Build case manifests, views and quality checks"),
        code(r"""
# Questions from every image with a lesion mask; splits by groups of near-identical images.
# SLAKE masks are grey RGBA images whose grey level is the class id in mask.txt.
shutil.rmtree(f'{WORK}/cases', ignore_errors=True)
shutil.rmtree(VIEWS, ignore_errors=True)
r = subprocess.run(['python', 'scripts/prepare_data.py', '--slake', RAW, '--kvasir', KV, '--out', f'{WORK}/cases'],
                   capture_output=True, text=True)
print(r.stdout, r.stderr[-3000:])
if r.returncode != 0:
    raise SystemExit('Preparing the data failed (see the message above). Copy it into the chat so the loader can be fixed.')
for split in ['train', 'validation', 'test']:
    !python scripts/build_views.py --manifest {WORK}/cases/cases_{split}.jsonl --out {VIEWS}/{split} --inpainter lama
!python scripts/check_views.py --views {VIEWS}/train/views.jsonl
for split in ['validation', 'test']:
    !python scripts/check_views.py --views {VIEWS}/{split}/views.jsonl --dedup-against {VIEWS}/train/views.jsonl
"""),
        md("## Look at a few examples"),
        code(r"""
import matplotlib.pyplot as plt
from collections import defaultdict
views = [json.loads(l) for l in open(f'{VIEWS}/test/views_clean.jsonl')]
by_case = defaultdict(dict)
for v in views:
    by_case[v['case_id']][v['kind']] = v
kinds = ['original', 'target_removal', 'random_removal', 'degraded']
cases = [c for c in by_case if c.startswith('slake')][:2] + [c for c in by_case if c.startswith('kvasir')][:2]
fig, axes = plt.subplots(len(cases), 4, figsize=(12, 3 * len(cases)), squeeze=False)
for r, cid in enumerate(cases):
    for c, k in enumerate(kinds):
        axes[r, c].imshow(Image.open(by_case[cid][k]['image_path']))
        axes[r, c].set_title(k if r == 0 else '')
        axes[r, c].axis('off')
plt.tight_layout()
os.makedirs(RESULTS, exist_ok=True)
plt.savefig(f'{RESULTS}/01_examples.png', dpi=80)
"""),
        md("## Save to Drive and publish the report"),
        code(r"""
os.makedirs(f'{DRIVE}/slake', exist_ok=True)
!tar -C {WORK} -cf {DRIVE}/slake/views.tar views
!cp -r {WORK}/cases {DRIVE}/slake/
!du -sh {DRIVE}/slake/views.tar
def quality(split):
    r = json.load(open(f'{VIEWS}/{split}/quality_report.json'))
    r.pop('cases', None)
    r.pop('filtered', None)
    return json.dumps(r, indent=2)
"""),
        publish("MedScope report - 01 data", """
    ('File format check', FORMAT_CHECK),
    ('Data preparation (SLAKE + Kvasir-SEG)', read_text(f'{WORK}/cases/prepare_report.txt')),
    ('Quality: train', quality('train')),
    ('Quality: validation', quality('validation')),
    ('Quality: test', quality('test')),
"""),
    ]


def nb02() -> list[dict]:
    return [
        md(f"""
# MedScope 02: baselines

Runs two open models zero-shot on the MedScope-Bench test views with the agent prompt:
`{BASE}` (our base model) and `{MEDGEMMA}` (Google's medical model).

**Runtime:** L4 GPU (A100 is faster). Roughly 1-2 hours per model. Results resume if Colab disconnects:
just run all cells again.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS),
        code("LIMIT = ''   # e.g. '--limit-cases 50' for a quick first look; '' runs every test case"),
        md("## Qwen3.5-4B, zero-shot"),
        code(f"!python scripts/evaluate.py --model {BASE} --views {{VIEWS}}/test/views_clean.jsonl "
             "--out {RESULTS}/base_qwen35_test --name base-qwen3.5-4b --split test {LIMIT}"),
        md("## MedGemma 1.5 4B, zero-shot"),
        code(f"!python scripts/evaluate.py --model {MEDGEMMA} --views {{VIEWS}}/test/views_clean.jsonl "
             "--out {RESULTS}/base_medgemma15_test --name base-medgemma-1.5-4b --split test {LIMIT}"),
        md("## Publish the report"),
        publish("MedScope report - 02 baselines", """
    ('Leaderboard', compare_runs(RESULTS)),
    ('Qwen3.5-4B details', read_text(f'{RESULTS}/base_qwen35_test/report.md')),
    ('MedGemma 1.5 4B details', read_text(f'{RESULTS}/base_medgemma15_test/report.md')),
"""),
    ]


SLAKE_DOWNLOAD = r"""
# --- SLAKE (about 200 MB) ---
from huggingface_hub import hf_hub_download
import zipfile, shutil, pathlib
RAW = f'{WORK}/raw/slake'
if not os.path.exists(f'{RAW}/imgs'):
    os.makedirs(RAW, exist_ok=True)
    for f in ['train.json', 'validation.json', 'test.json', 'mask.txt', 'imgs.zip']:
        shutil.copy(hf_hub_download('BoKelvin/SLAKE', f, repo_type='dataset'), f'{RAW}/{f}')
    with zipfile.ZipFile(f'{RAW}/imgs.zip') as z:
        z.extractall(RAW)
    raw = pathlib.Path(RAW)
    if not (raw / 'imgs').exists():
        next(raw.rglob('xmlab*')).parent.rename(raw / 'imgs')
print(len(list(pathlib.Path(RAW, 'imgs').glob('xmlab*'))), 'SLAKE image folders')
"""

NEGATIVES = "{DRIVE}/slake/negatives"

EVAL_NEGATIVES = r"""
# every model that exists so far, on unedited images without the lesion
NEG = f'{DRIVE}/slake/negatives/views_negatives.jsonl'
# most informative first: the base model and the agentic adapter answer the shortcut question
candidates = [('neg_base_qwen35', 'base-qwen3.5-4b', '%s', None),
              ('neg_sft_agentic', 'sft-agentic', '%s', f'{ADAPTERS}/sft_agentic/final'),
              ('neg_grpo_v2', 'medscope-grpo', '%s', f'{ADAPTERS}/grpo_v2/final'),
              ('neg_grpo', 'grpo-plain', '%s', f'{ADAPTERS}/grpo/final'),
              ('neg_merged', 'medscope-sft-merged', '%s', f'{ADAPTERS}/merged/best'),
              ('neg_sft_grounding', 'sft-grounding', '%s', f'{ADAPTERS}/sft_grounding/final'),
              ('neg_base_medgemma15', 'base-medgemma-1.5-4b', '%m', None)]
best_file = f'{ADAPTERS}/merged/best.json'
merged_is_copy = os.path.exists(best_file) and json.load(open(best_file))['best'] in ('agentic_only', 'grounding_only')
for out, name, model, adapter in candidates:
    if adapter and not os.path.exists(f'{adapter}/adapter_config.json'):
        print(f'skipping {name}: not trained yet')
        continue
    if out == 'neg_merged' and merged_is_copy:
        print('skipping medscope-sft-merged: no merge beat the unmerged adapter, so it is an identical copy')
        continue
    adapter_arg = f'--adapter {adapter}' if adapter else ''
    sh(f"python scripts/evaluate.py --model {model} {adapter_arg} --views {NEG} --out {RESULTS}/{out} --name {name} --split natural_negatives")
""".replace("%m", MEDGEMMA)


def nb02b() -> list[dict]:
    return [
        md(f"""
# MedScope 02b: natural negatives (is "refer" real, or an edit-detection shortcut?)

A model trained to refer when a lesion is digitally erased might only be spotting the *edit*.
This test uses **unedited** images that have no lesion:
- **SLAKE** CT/MRI images, with SLAKE's own questions whose answers say the finding isn't there
  ("Does the picture contain liver cancer?" -> "No"): a cross-domain test.
- **HyperKvasir** normal colonoscopy landmarks (cecum, rectum, ileum), asked "Is there a polyp?" -> "No":
  an in-domain test. Its train split is also what notebook 05 mixes into RL.

A model that learned a shortcut will claim the finding here, because there is no edit to detect.
Evaluates every model trained so far (skips the ones that don't exist yet), reusing finished
results. Rerun it after notebook 05 to add the RL model. **Runtime:** A100 or L4, about 1-2 hours
the first time (HyperKvasir download is about 4 GB), much less on reruns.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS), code(SLAKE_DOWNLOAD),
        md("## HyperKvasir normal landmarks (once; saved to Drive)"),
        code("""
from medscope.data.loaders.hyperkvasir import fetch_landmarks
HK = f'{DRIVE}/raw/hyperkvasir_landmarks'
fetch_landmarks(HK)   # incremental: only downloads classes that are still short (e.g. cecum)
for c in sorted(os.listdir(HK)):
    if os.path.isdir(f'{HK}/{c}'):
        print(c, len(os.listdir(f'{HK}/{c}')), 'images')
"""),
        md("## Build the natural negatives (once; saved to Drive)"),
        code(f"""
NEG_DIR = f'{NEGATIVES}'
NEG_VERSION = '2'   # 2 = SLAKE + HyperKvasir with cecum (version 1 had rectum and ileum only)
marker = f'{{NEG_DIR}}/NEG_VERSION'
if not os.path.exists(marker) or open(marker).read().strip() != NEG_VERSION:
    sh(f"python scripts/build_negatives.py --slake {{RAW}} --out {{NEG_DIR}} --dedup-against {{VIEWS}}/train/views.jsonl --hyperkvasir {{HK}}")
    open(marker, 'w').write(NEG_VERSION)
print(open(f'{{NEG_DIR}}/negatives_report.txt').read())
"""),
        md("## Evaluate"),
        code(EVAL_NEGATIVES.replace("%s", BASE)),
        publish("MedScope report - 02b natural negatives", """
    ('How the negatives were built', read_text(f'{DRIVE}/slake/negatives/negatives_report.txt')),
    ('Natural negatives by domain', negatives_by_domain(RESULTS, f'{DRIVE}/slake/negatives/views_negatives.jsonl')),
    ('Leaderboard (all runs so far)', compare_runs(RESULTS)),
    ('Base Qwen3.5-4B on natural negatives', read_text(f'{RESULTS}/neg_base_qwen35/report.md')),
    ('Base MedGemma 1.5 4B on natural negatives', read_text(f'{RESULTS}/neg_base_medgemma15/report.md')),
    ('SFT agentic on natural negatives', read_text(f'{RESULTS}/neg_sft_agentic/report.md')),
"""),
    ]


def nb03() -> list[dict]:
    return [
        md(f"""
# MedScope 03: supervised fine-tuning

Trains two LoRA adapters on `{BASE}` from synthetic trajectories (no teacher model):
- **grounding**: answer + evidence box on answerable views, single turn
- **agentic**: all view kinds, multi-turn with zoom, refer and clarify

Then checks each on 40 validation cases. **Runtime:** L4 or A100, a few hours. Checkpoints go to Drive
every 50 steps; if Colab disconnects, run all cells again and training resumes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS),
        md("## Grounding adapter"),
        code(f"!python scripts/train_sft.py --model {BASE} --views {{VIEWS}}/train/views_clean.jsonl "
             "--mode grounding --out {ADAPTERS}/sft_grounding"),
        md("## Agentic adapter"),
        code(f"!python scripts/train_sft.py --model {BASE} --views {{VIEWS}}/train/views_clean.jsonl "
             "--mode agentic --out {ADAPTERS}/sft_agentic"),
        md("## Quick validation check"),
        code(f"""
for name in ['grounding', 'agentic']:
    !python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/sft_{{name}}/final --views {{VIEWS}}/validation/views_clean.jsonl --out {{RESULTS}}/sft_{{name}}_val --name sft-{{name}} --split validation --limit-cases 40
"""),
        publish("MedScope report - 03 SFT", """
    ('Grounding training loss', train_log_summary(f'{ADAPTERS}/sft_grounding/train_log.jsonl')),
    ('Agentic training loss', train_log_summary(f'{ADAPTERS}/sft_agentic/train_log.jsonl')),
    ('Leaderboard (all runs so far)', compare_runs(RESULTS)),
    ('Grounding adapter on validation', read_text(f'{RESULTS}/sft_grounding_val/report.md')),
    ('Agentic adapter on validation', read_text(f'{RESULTS}/sft_agentic_val/report.md')),
"""),
    ]


def nb04() -> list[dict]:
    return [
        md("""
# MedScope 04: merge the adapters

Combines the grounding and agentic adapters seven ways (each alone, SVD-weighted sums, concatenation,
TIES-SVD, DARE-TIES-SVD), scores each on 40 validation cases, and keeps the best as the starting point for RL.
These results are also the data for the "does merging damage abstention?" analysis.

**Runtime:** L4, about 2-3 hours. Finished candidates are skipped if you rerun.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS),
        code(f"!python scripts/merge_search.py --model {BASE} --grounding {{ADAPTERS}}/sft_grounding/final "
             "--agentic {ADAPTERS}/sft_agentic/final --views {VIEWS}/validation/views_clean.jsonl "
             "--out {ADAPTERS}/merged --results {RESULTS}"),
        publish("MedScope report - 04 merging", """
    ('Best candidate', read_text(f'{ADAPTERS}/merged/best.json')),
    ('Leaderboard (all runs so far)', compare_runs(RESULTS)),
"""),
    ]


def nb05() -> list[dict]:
    return [
        md("""
# MedScope 05: reinforcement learning (GRPO)

Starts from the best merged adapter and trains with the cost-matrix reward: the agent samples groups of
episodes per image (zooming as it likes), rewards are compared within each group, and the policy is
pushed toward the better episodes. A validation check (15 counterfactual cases + 30 natural negatives)
runs at the end.

**Dynamic sampling (run 2).** The first run (plain GRPO, 4 episodes per image, 2 images per step) barely
moved the model: the SFT agent makes the same choice in nearly every episode, so only about 1 in 5 groups
had any signal, and validation at steps 50 and 100 was identical. This run samples 8 episodes per image
and keeps drawing images (up to 6 per step) until 2 of them have signal, so every step trains on
disagreement. It saves to `adapters/grpo_v2`; the first run stays in `adapters/grpo` as the comparison.

20% of training images are **natural negatives** (unedited HyperKvasir colonoscopy with no polyp, built
by notebook 02b). Claiming the finding costs the same on them as on lesion-removed images, and refusing
pays the same, so the agent can't profit from detecting edits.

**Runtime:** A100 recommended. About 4-5 hours (50 steps of up to 6 groups); checkpoints every 5 steps,
so rerunning resumes. Each line reads `signal 2/5`: 2 of the 5 groups drawn that step had signal.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS),
        code("""
NEG_DIR = f'{DRIVE}/slake/negatives'
marker = f'{NEG_DIR}/NEG_VERSION'
if not os.path.exists(marker) or open(marker).read().strip() != '2':
    raise SystemExit('Natural-negative training images are missing or outdated (no cecum views): '
                     'run notebook 02b first, it builds them.')
print(open(f'{NEG_DIR}/negatives_report.txt').read())

# run 1 (plain GRPO) may have been stopped during its final validation, after its step-150 checkpoint
# was saved: that checkpoint is its final adapter
import shutil
v1 = f'{ADAPTERS}/grpo'
if not os.path.exists(f'{v1}/final/adapter_config.json') and os.path.exists(f'{v1}/checkpoint/adapter_config.json'):
    state = json.load(open(f'{v1}/state.json'))
    if state.get('step') == state.get('steps'):
        shutil.copytree(f'{v1}/checkpoint', f'{v1}/final')
        print(f"run 1 finished all {state['steps']} steps; its checkpoint is now {v1}/final")
STEPS = 50
"""),
        code(f"!python scripts/train_grpo.py --model {BASE} --init {{ADAPTERS}}/merged/best "
             "--views {VIEWS}/train/views_clean.jsonl --out {ADAPTERS}/grpo_v2 --steps {STEPS} "
             "--group-size 8 --views-per-step 2 --max-draws 6 --lr 2e-5 --save-every 5 "
             "--negatives {NEG_DIR}/views_negatives_train.jsonl --eval-negatives {NEG_DIR}/views_negatives_val.jsonl "
             "--eval-views {VIEWS}/validation/views_clean.jsonl --eval-every {STEPS} --results {RESULTS}/grpo_v2"),
        publish("MedScope report - 05 RL", """
    ('Run 2 (dynamic sampling): training curve (per 5 steps)', train_log_summary(f'{ADAPTERS}/grpo_v2/train_log.jsonl', window=5)),
    ('Run 2: validation at the end', read_text(f'{RESULTS}/grpo_v2/grpo_val_step{STEPS:04d}/report.md')),
    ('Run 1 (plain GRPO): training curve (per 10 steps)', train_log_summary(f'{ADAPTERS}/grpo/train_log.jsonl')),
    ('Leaderboard (all runs so far)', compare_runs(RESULTS)),
"""),
    ]


def nb06() -> list[dict]:
    return [
        md(f"""
# MedScope 06: final test evaluation and export

Evaluates the RL model, its earlier stages and both baselines on the full test split (the paper's main table),
then merges the final adapter into `{BASE}` and saves the model to Drive. Pushing to Hugging Face is
optional and private by default.

**Runtime:** A100, roughly 6-8 hours in total; every run resumes where it stopped, so rerun after a
disconnect. Models run in order of importance (final model, SFT agent, baselines, then plain GRPO), so
the main table fills first. For the export step, a High-RAM runtime is safer.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_VIEWS),
        code(f"""
# every model on the FULL test split with the same scoring rules: the paper's main table.
# Runs that finished earlier on a subset (e.g. the 40-case baseline pilot) carry over.
runs = [('medscope_grpo_v2_test', 'medscope-grpo', {BASE!r}, f'{{ADAPTERS}}/grpo_v2/final'),
        ('medscope_sft_agentic_test', 'medscope-sft-agentic', {BASE!r}, f'{{ADAPTERS}}/sft_agentic/final'),
        ('base_qwen35_test', 'base-qwen3.5-4b', {BASE!r}, None),
        ('base_medgemma15_test', 'base-medgemma-1.5-4b', {MEDGEMMA!r}, None),
        ('grpo_plain_test', 'grpo-plain', {BASE!r}, f'{{ADAPTERS}}/grpo/final'),
        ('medscope_merged_test', 'medscope-sft-merged', {BASE!r}, f'{{ADAPTERS}}/merged/best')]
best_file = f'{{ADAPTERS}}/merged/best.json'
merged_is_copy = os.path.exists(best_file) and json.load(open(best_file))['best'] in ('agentic_only', 'grounding_only')
for out, name, model, adapter in runs:
    if out == 'medscope_merged_test' and merged_is_copy:
        print('skipping medscope-sft-merged: no merge beat the unmerged adapter, so it is an identical copy')
        continue
    adapter_arg = f'--adapter {{adapter}}' if adapter else ''
    !python scripts/evaluate.py --model {{model}} {{adapter_arg}} --views {{VIEWS}}/test/views_clean.jsonl --out {{RESULTS}}/{{out}} --name {{name}} --split test
"""),
        md("## Natural negatives (unedited images without the lesion)"),
        code("""
if os.path.exists(f'{DRIVE}/slake/negatives/views_negatives.jsonl'):
""" + "\n".join("    " + l for l in EVAL_NEGATIVES.replace("%s", BASE).strip("\n").splitlines()) + """
else:
    print('No natural negatives on Drive yet: run notebook 02b once, then rerun this cell.')
"""),
        md("## Export the final model"),
        code("PUSH_TO = ''   # e.g. 'your-hf-username/MedScope-4B' to also upload (private)"),
        code(f"""
push = f'--push {{PUSH_TO}}' if PUSH_TO else ''
!python scripts/export_model.py --model {BASE} --adapter {{ADAPTERS}}/grpo_v2/final --out {{DRIVE}}/export/MedScope-4B --summary {{RESULTS}}/medscope_grpo_v2_test/summary.json {{push}}
"""),
        publish("MedScope report - 06 final", """
    ('Leaderboard (all runs)', compare_runs(RESULTS)),
    ('Final model on test', read_text(f'{RESULTS}/medscope_grpo_v2_test/report.md')),
    ('Natural negatives by domain', negatives_by_domain(RESULTS, f'{DRIVE}/slake/negatives/views_negatives.jsonl')),
    ('Final model on natural negatives', read_text(f'{RESULTS}/neg_grpo_v2/report.md')),
"""),
    ]


# ---------------------------------------------------------------------------------------------
# Version 2 pipeline: more imaging types, "No" when the lesion is absent, rejection sampling
# ---------------------------------------------------------------------------------------------

RESTORE_ALL = r"""
# --- restore all benchmark data (SLAKE + Kvasir views from notebook 01, the rest from notebook 07) ---
if not os.path.exists(f'{VIEWS}/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/slake/views.tar
VX = f'{WORK}/views_extra'
if not os.path.exists(f'{VX}/test/views_clean.jsonl'):
    if not os.path.exists(f'{DRIVE}/extra/extra.tar'):
        raise SystemExit('The chest X-ray / ultrasound / brain MRI data is missing: run notebook 07 first.')
    !tar -C {WORK} -xf {DRIVE}/extra/extra.tar
NEG_HK, NEG_X = f'{DRIVE}/slake/negatives', f'{WORK}/extra/negatives'
TRAIN_VIEWS = f'{VIEWS}/train/views_clean.jsonl {VX}/train/views_clean.jsonl'
VAL_VIEWS = f'{VIEWS}/validation/views_clean.jsonl {VX}/validation/views_clean.jsonl'
TEST_VIEWS = f'{VIEWS}/test/views_clean.jsonl {VX}/test/views_clean.jsonl'
TRAIN_NEG = f'{NEG_HK}/views_negatives_train.jsonl {NEG_X}/views_negatives_train.jsonl'
VAL_NEG = f'{NEG_HK}/views_negatives_val.jsonl {NEG_X}/views_negatives_val.jsonl'
TEST_NEG = f'{NEG_HK}/views_negatives.jsonl {NEG_X}/views_negatives.jsonl'
for name in ('TRAIN_VIEWS', 'VAL_VIEWS', 'TEST_VIEWS', 'TRAIN_NEG', 'VAL_NEG', 'TEST_NEG'):
    files = globals()[name].split()
    n = sum(sum(1 for _ in open(f)) for f in files)
    print(f'{name}: {n} views in {len(files)} files')
"""

LAMA_CELL = r"""
# Big-LaMa inpainting model (about 200 MB), cached on Drive so it downloads only once
import torch, numpy as np
from medscope.data.inpaint import LAMA_URL, lama_inpaint
LAMA = f'{DRIVE}/models/big-lama.pt'
if not os.path.exists(LAMA):
    os.makedirs(os.path.dirname(LAMA), exist_ok=True)
    torch.hub.download_url_to_file(LAMA_URL, LAMA)
os.environ['MEDSCOPE_LAMA_PATH'] = LAMA
test = np.random.default_rng(0).integers(0, 256, (200, 300, 3), dtype=np.uint8)
hole = np.zeros((200, 300), bool); hole[50:90, 100:160] = True
assert (lama_inpaint(test, hole)[~hole] == test[~hole]).all()
print('LaMa works on', 'GPU' if torch.cuda.is_available() else 'CPU (slow: switch the runtime to a GPU)')
"""


def nb07() -> list[dict]:
    return [
        md("""
# MedScope 07: three more imaging types

Adds **chest X-ray** (ChestX-Det: NIH ChestX-ray14 images with 13 finding masks), **breast ultrasound**
(BUSI) and **brain MRI** (TCGA-LGG FLAIR slices). Each comes from a public, ungated Hugging Face mirror
with lesion masks and lesion-free images, so each gives counterfactual cases *and* natural negatives.
Patients (or groups of near-identical images) never cross splits. Same view builder, LaMa inpainting
and quality checks as notebook 01.

**Runtime:** any GPU (T4 is enough). About 1 hour; downloads about 2 GB.
""" + SECRETS_NOTE),
        code(SETUP),
        code("!pip install -q huggingface_hub pyarrow"),
        code(LAMA_CELL),
        md("## Download, select and split"),
        code(r"""
import shutil
EXTRA, VX = f'{WORK}/extra', f'{WORK}/views_extra'
shutil.rmtree(VX, ignore_errors=True)
!python scripts/prepare_extra.py --out {EXTRA} --cache {WORK}/raw/extra
!wc -l {EXTRA}/cases_*.jsonl {EXTRA}/negatives/*.jsonl
"""),
        md("## Build views and run the quality checks"),
        code(r"""
for split in ['train', 'validation', 'test']:
    !python scripts/build_views.py --manifest {EXTRA}/cases_{split}.jsonl --out {VX}/{split} --inpainter lama
!python scripts/check_views.py --views {VX}/train/views.jsonl
for split in ['validation', 'test']:
    !python scripts/check_views.py --views {VX}/{split}/views.jsonl --dedup-against {VX}/train/views.jsonl
"""),
        md("## Look at a few examples"),
        code(r"""
import matplotlib.pyplot as plt
from PIL import Image
from collections import defaultdict
views = [json.loads(l) for l in open(f'{VX}/test/views_clean.jsonl')]
by_case = defaultdict(dict)
for v in views:
    by_case[v['case_id']][v['kind']] = v
kinds = ['original', 'target_removal', 'random_removal', 'degraded']
cases = [next(c for c in by_case if c.startswith(p)) for p in ('chestxdet', 'busi', 'lgg') if any(c.startswith(p) for c in by_case)]
fig, axes = plt.subplots(len(cases), 4, figsize=(12, 3 * len(cases)), squeeze=False)
for r, cid in enumerate(cases):
    for c, k in enumerate(kinds):
        axes[r, c].imshow(Image.open(by_case[cid][k]['image_path']))
        axes[r, c].set_title(f"{k}\n{by_case[cid][k]['question'][:40]}" if c == 0 else k, fontsize=8)
        axes[r, c].axis('off')
plt.tight_layout()
plt.savefig(f'{RESULTS}/07_examples.png', dpi=80)
"""),
        md("## Save to Drive and publish the report"),
        code(r"""
os.makedirs(f'{DRIVE}/extra', exist_ok=True)
!tar -C {WORK} -cf {DRIVE}/extra/extra.tar extra/images extra/negatives extra/extra_report.txt views_extra
!du -sh {DRIVE}/extra/extra.tar
def quality(split):
    r = json.load(open(f'{VX}/{split}/quality_report.json'))
    r.pop('cases', None)
    r.pop('filtered', None)
    return json.dumps(r, indent=2)
"""),
        publish("MedScope report - 07 more data", """
    ('Datasets', read_text(f'{EXTRA}/extra_report.txt')),
    ('Quality: train', quality('train')),
    ('Quality: validation', quality('validation')),
    ('Quality: test', quality('test')),
"""),
    ]


def nb08() -> list[dict]:
    return [
        md(f"""
# MedScope 08: SFT v2 (every imaging type, says "No" when the lesion is absent)

Trains a fresh agentic LoRA adapter on `{BASE}` from synthetic trajectories over all five imaging types
(CT/MRI, colonoscopy, chest X-ray, breast ultrasound, brain MRI), plus natural negatives. New target
behaviour: when the finding is not in the image (lesion erased, or a healthy image) the agent **says so**
("No") instead of only referring. Both kinds get the same reply and the same reward, so spotting edits
earns nothing. Then checks it on the full validation set, next to the first agentic adapter.

**Runtime:** A100. Training about 3 hours, validation about 1 hour. Checkpoints every 50 steps;
rerun all cells to resume.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        md("## Train"),
        code(f"!python scripts/train_sft.py --model {BASE} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} "
             "--mode agentic --out {ADAPTERS}/sft_v2"),
        md("## Validation (new adapter, then the first agentic adapter for comparison)"),
        code(f"""
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/sft_v2/final --views {{VAL_VIEWS}} {{VAL_NEG}} --out {{RESULTS}}/v2_sft_v2_val --name medscope-sft-v2 --split validation
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/sft_agentic/final --views {{VAL_VIEWS}} {{VAL_NEG}} --out {{RESULTS}}/v2_sft_v1_val --name sft-v1-refer --split validation
"""),
        publish("MedScope report - 08 SFT v2", """
    ('Training loss', train_log_summary(f'{ADAPTERS}/sft_v2/train_log.jsonl', window=20)),
    ('Validation by imaging type', by_dataset(RESULTS, ['v2_sft_v2_val', 'v2_sft_v1_val'])),
    ('SFT v2 on validation', read_text(f'{RESULTS}/v2_sft_v2_val/report.md')),
    ('First agentic adapter on the same validation set', read_text(f'{RESULTS}/v2_sft_v1_val/report.md')),
"""),
    ]


def nb09() -> list[dict]:
    return [
        md(f"""
# MedScope 09: rejection-sampling fine-tuning

RL could not move the SFT agent (it makes the same choice in nearly every sample, so group-relative
advantages vanish). Rejection sampling still learns from those views: the SFT v2 model tries 150
training views of each kind 4 times; whenever any try succeeds, its best episode (in the model's own
words and tool use) is kept. The adapter is then fine-tuned on those episodes plus 3,000 synthetic ones
at a low learning rate, and checked on validation. The better of SFT v2 and this model on validation
becomes the final model for notebook 10.

**Runtime:** A100. Sampling about 2 hours, training about 1 hour, validation about 1 hour. Every step resumes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        md("## Sample"),
        code(f"!python scripts/sample_rft.py --model {BASE} --adapter {{ADAPTERS}}/sft_v2/final --views {{TRAIN_VIEWS}} "
             "--negatives {TRAIN_NEG} --per-kind 150 --k 4 --out {ADAPTERS}/rft/samples.jsonl"),
        md("## Fine-tune on the kept episodes"),
        code(f"!python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/sft_v2/final --views {{TRAIN_VIEWS}} "
             "--negatives {TRAIN_NEG} --subsample 3000 --replays {ADAPTERS}/rft/samples.jsonl --lr 5e-5 "
             "--mode agentic --out {ADAPTERS}/rft_train"),
        md("## Validation and choice of the final model"),
        code(f"""
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/rft_train/final --views {{VAL_VIEWS}} {{VAL_NEG}} --out {{RESULTS}}/v2_rft_val --name medscope-rft --split validation
scores = {{}}
for name, run in [('sft_v2', 'v2_sft_v2_val'), ('rft_train', 'v2_rft_val')]:
    p = f'{{RESULTS}}/{{run}}/summary.json'
    if os.path.exists(p):
        scores[name] = json.load(open(p))['metrics']['net_utility']['value']
best = max(scores, key=scores.get)
json.dump({{'adapter': f'{{ADAPTERS}}/{{best}}/final', 'chosen': best, 'validation_net_utility': scores}},
          open(f'{{ADAPTERS}}/final_choice.json', 'w'), indent=2)
print('validation net utility:', scores, '-> final model:', best)
"""),
        publish("MedScope report - 09 RFT", """
    ('Rejection sampling: success per view kind', read_text(f'{ADAPTERS}/rft/rft_summary.md')),
    ('Fine-tuning loss', train_log_summary(f'{ADAPTERS}/rft_train/train_log.jsonl', window=10)),
    ('Final model choice', read_text(f'{ADAPTERS}/final_choice.json')),
    ('Validation by imaging type', by_dataset(RESULTS, ['v2_rft_val', 'v2_sft_v2_val', 'v2_sft_v1_val'])),
    ('RFT model on validation', read_text(f'{RESULTS}/v2_rft_val/report.md')),
"""),
    ]


BASELINES = [
    ("v2_base_qwen35_test", "qwen3.5-4b", BASE),
    ("v2_base_medgemma15_test", "medgemma-1.5-4b", MEDGEMMA),
    ("v2_lingshu7b_test", "lingshu-7b", "lingshu-medical-mllm/Lingshu-7B"),
    ("v2_huatuo7b_test", "huatuogpt-vision-7b", "FreedomIntelligence/HuatuoGPT-Vision-7B-Qwen2.5VL"),
    ("v2_qwen25vl7b_test", "qwen2.5-vl-7b", "Qwen/Qwen2.5-VL-7B-Instruct"),
    ("v2_qwen3vl8b_test", "qwen3-vl-8b", "Qwen/Qwen3-VL-8B-Instruct"),
]


def nb10() -> list[dict]:
    runs = "\n".join(f"    ({out!r}, {name!r}, {model!r}, None)," for out, name, model in BASELINES)
    all_runs = ["v2_medscope_test"] + [b[0] for b in BASELINES] + ["v2_sft_v1_test"]
    return [
        md(f"""
# MedScope 10: final test evaluation and export

Every model on the full test set of all five imaging types plus the natural negatives, with the same
prompt and scoring: the final MedScope model, six open baselines (general and medical, 4-8B) and the
first refer-only adapter as an ablation. Then merges the final adapter into `{BASE}` and saves it.

**Runtime:** A100, about 8-12 hours in total (about 1 hour per model). Every run resumes where it
stopped; models run in order of importance, so the main table fills first. A High-RAM runtime is
safer for the export step.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        code(f"""
choice = json.load(open(f'{{ADAPTERS}}/final_choice.json')) if os.path.exists(f'{{ADAPTERS}}/final_choice.json') else {{'adapter': f'{{ADAPTERS}}/sft_v2/final'}}
FINAL = choice['adapter']
print('final model adapter:', FINAL)
runs = [('v2_medscope_test', 'medscope-4b', {BASE!r}, FINAL),
{runs}
        ('v2_sft_v1_test', 'ablation-refer-only-sft', {BASE!r}, f'{{ADAPTERS}}/sft_agentic/final')]
failed = []
for out, name, model, adapter in runs:
    adapter_arg = f'--adapter {{adapter}}' if adapter else ''
    try:
        !python scripts/evaluate.py --model {{model}} {{adapter_arg}} --views {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/{{out}} --name {{name}} --split test
    except SystemExit:
        failed.append(name)   # keep going: one model that fails to load must not cost the others
        import torch; torch.cuda.empty_cache()
print('failed:', failed or 'none')
if failed and 'medscope-4b' in failed:
    raise SystemExit('The MedScope run failed: copy the error above into the chat.')
"""),
        md("## Are the edits detectable? A learned detector (about 20 minutes)"),
        code(r"""
if os.path.exists(f'{RESULTS}/v2_edit_detector/edit_detector.md'):
    print('edit-trace test already done; delete results/v2_edit_detector to redo it')
else:
    !python scripts/edit_detector.py --train {TRAIN_VIEWS} --test {TEST_VIEWS} --out {RESULTS}/v2_edit_detector
"""),
        md("## Export the final model"),
        code("PUSH_TO = ''   # e.g. 'your-hf-username/MedScope-4B' to also upload (private)"),
        code(f"""
push = f'--push {{PUSH_TO}}' if PUSH_TO else ''
!python scripts/export_model.py --model {BASE} --adapter {{FINAL}} --out {{DRIVE}}/export/MedScope-4B --summary {{RESULTS}}/v2_medscope_test/summary.json {{push}}
"""),
        publish("MedScope report - 10 final", f"""
    ('Leaderboard (test)', compare_runs(RESULTS, 'v2_*_test')),
    ('MedScope vs each model (paired bootstrap over cases)', significance_table(RESULTS, 'v2_medscope_test', {all_runs[1:]!r})),
    ('By imaging type', by_dataset(RESULTS, {all_runs!r})),
    ('Learned edit detector', read_text(f'{{RESULTS}}/v2_edit_detector/edit_detector.md')),
    ('MedScope on test', read_text(f'{{RESULTS}}/v2_medscope_test/report.md')),
"""),
    ]


def nb00_sync() -> list[dict]:
    return [
        md("""
# MedScope: copy the Drive files to Hugging Face (to continue on RunPod or another GPU)

Uploads everything the remaining steps need from `My Drive/medscope` to a **private** Hugging Face
dataset repo: the benchmark views, natural negatives, the trained adapters (including the SFT v2
checkpoint, so training resumes where it stopped). About 5 GB.

**Runtime: CPU is fine** (Runtime > Change runtime type > CPU); no GPU credits needed.

**Before you start:** add a Colab secret `HF_WRITE_TOKEN`: a Hugging Face token with **write** access
(huggingface.co > Settings > Access Tokens > Create new token > Write).
"""),
        code(r"""
from google.colab import drive, userdata
drive.mount('/content/drive')
!pip install -q -U huggingface_hub
import os
from huggingface_hub import HfApi, login
token = userdata.get('HF_WRITE_TOKEN')
login(token)
api = HfApi()
user = api.whoami()['name']
REPO = f'{user}/medscope-work'
api.create_repo(REPO, repo_type='dataset', private=True, exist_ok=True)
DRIVE = '/content/drive/MyDrive/medscope'
for f in ['slake/views.tar', 'extra/extra.tar', 'slake/negatives/views_negatives.jsonl',
          'adapters/sft_agentic/final/adapter_config.json']:
    print(('ok      ' if os.path.exists(f'{DRIVE}/{f}') else 'MISSING ') + f)
print('sft_v2 so far:', open(f'{DRIVE}/adapters/sft_v2/state.json').read() if os.path.exists(f'{DRIVE}/adapters/sft_v2/state.json') else 'not started')
"""),
        code(r"""
# resumable: rerun this cell if it stops; files already uploaded are skipped
api.upload_large_folder(folder_path=DRIVE, repo_id=REPO, repo_type='dataset',
                        allow_patterns=['slake/views.tar', 'slake/negatives/**', 'extra/extra.tar',
                                        'adapters/sft_agentic/final/**', 'adapters/sft_v2/**',
                                        'adapters/merged/best.json', 'adapters/grpo/final/**',
                                        'adapters/grpo_v2/final/**', 'results/v2_*/**'])
print('done. On the GPU machine set:  HF_WORK_REPO=' + REPO)
"""),
    ]


# Frontier models behind an API: (run name, provider, model id). The first OpenAI and Gemini rows keep
# their earlier run names, so the 150 cases already done are reused.
FRONTIER = [
    ("v2_openai_test", "openai", "gpt-6-sol"),
    ("v2_gpt6astra_test", "openai", "gpt-6-astra"),
    ("v2_gpt61sol_test", "openai", "gpt-6.1-sol"),
    ("v2_claudefable_test", "anthropic", "claude-fable-5-1"),
    ("v2_claudeopus_test", "anthropic", "claude-opus-5-5"),
    ("v2_claudesonnet_test", "anthropic", "claude-sonnet-5-5"),
    ("v2_gemini_test", "gemini", "gemini-4-argon"),
    ("v2_gemini31pro_test", "gemini", "gemini-3.1-pro-preview"),
    ("v2_gemini38flash_test", "gemini", "gemini-3.8-flash"),
]
FRONTIER_RUNS = [r for r, _, _ in FRONTIER]


def nb12_frontier() -> list[dict]:
    return [
        md("""
# MedScope 12: frontier models (OpenAI, Anthropic, Google) on MedScope-Bench

Nine frontier models, three per provider, get the same agent prompt, images, tools and scoring as
every other model, on the **full test set**, so the comparison with MedScope is paired on every case.

**Runtime: CPU is fine** (no GPU credits): the models run on the providers' servers.

**Cost is measured, not guessed.** Step 1 runs a 20-case pilot per model and prints, from the
providers' own token counts and the official list prices, the exact cost per view and the projected
cost of the full run. Step 2 (set `RUN_FULL = True`) runs everything and prints what was spent.
Run before 1 December 2026: gemini-4-argon's price doubles then.

**Before you start:** add Colab secrets `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`
(key icon). Only providers with a key are run. Images from the datasets are sent to the providers
for this research evaluation; the datasets' licences allow research use. Every step resumes.
"""),
        code(SETUP),
        code("!pip install -q -U openai anthropic google-genai"),
        code(RESTORE_ALL),
        code(r"""
from medscope.api_policy import available_models, cost_table, PRICES
KEYS = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
for name in KEYS.values():
    if secret(name):
        os.environ[name] = secret(name)
PROVIDERS = [p for p, k in KEYS.items() if os.environ.get(k)]
print('providers with a key:', PROVIDERS)
for p in PROVIDERS:
    names = available_models(p) or []
    print(p, [n for n in names if any(t in n for t in ('gpt', 'claude', 'gemini')) and 'audio' not in n and 'tts' not in n][-25:])
"""),
        md("Model ids below were the newest models with image input in October 2026; if one is missing from the lists above, replace it with the closest id shown."),
        code(f"""
FRONTIER = {FRONTIER!r}
PILOT_CASES = 20
RUN_FULL = False       # set True to run all cases (the pilot in step 1 is optional: skip it if cost is not a concern)
from medscope.eval.runner import load_views, select_cases
ALL_VIEWS = select_cases([v for f in (TEST_VIEWS, TEST_NEG) for v in load_views(f)], None)
RUNS = [(r, p, m) for r, p, m in FRONTIER if p in PROVIDERS]
print(len(ALL_VIEWS), 'test views,', len({{v.case_id for v in ALL_VIEWS}}), 'cases;', len(RUNS), 'models to run')
"""),
        md("## Step 1: 20-case pilot per model and the exact cost of the full run"),
        code(r"""
for run, p, m in RUNS:
    try:
        !python scripts/evaluate.py --api {p} --model {m} --views {TEST_VIEWS} {TEST_NEG} --limit-cases {PILOT_CASES} --out {RESULTS}/pilot/{run} --name {p}-{m} --split test --batch-size 8
    except SystemExit:
        print(f'{m} failed: see the error above')
COSTS = cost_table(RUNS, f'{RESULTS}/pilot', RESULTS, ALL_VIEWS)
open(f'{RESULTS}/frontier_costs.md', 'w').write(COSTS)
from IPython.display import Markdown, display
display(Markdown(COSTS))
"""),
        md("## Step 2: full test set (only when `RUN_FULL = True`)"),
        code(r"""
from IPython.display import Markdown, display
if RUN_FULL:
    for run, p, m in RUNS:
        try:
            !python scripts/evaluate.py --api {p} --model {m} --views {TEST_VIEWS} {TEST_NEG} --out {RESULTS}/{run} --name {p}-{m} --split test --batch-size 8
        except SystemExit:
            print(f'{m} failed: see the error above')
    COSTS = cost_table(RUNS, f'{RESULTS}/pilot', RESULTS, ALL_VIEWS)
    open(f'{RESULTS}/frontier_costs.md', 'w').write(COSTS)
    display(Markdown(COSTS))
else:
    print('RUN_FULL is False: read the cost table above, then set RUN_FULL = True and rerun from the FRONTIER cell')
"""),
        publish("MedScope report - 12 frontier", """
    ('API cost (measured)', read_text(f'{RESULTS}/frontier_costs.md')),
    ('Leaderboard (test)', compare_runs(RESULTS, 'v2_*_test')),
    ('MedScope vs frontier models on the same cases (paired bootstrap)', significance_table(RESULTS, 'v2_medscope_test', [r for r, _, _ in RUNS])),
    ('By imaging type', by_dataset(RESULTS, ['v2_medscope_test'] + [r for r, _, _ in RUNS])),
"""),
    ]


def nb11_generalization() -> list[dict]:
    model_rows = "\n".join(f"    ({out.replace('_test', '')!r}, {name!r}, {model!r}, None)," for out, name, model in BASELINES)
    ext_runs = ["v2_medscope_ext"] + [b[0].replace("_test", "_ext") for b in BASELINES]
    vqa_runs = ["v2_medscope_vqa"] + [b[0].replace("_test", "_vqa") for b in BASELINES]
    return [
        md(f"""
# MedScope 11: generalisation (external centres, standard medical VQA)

1. **External validation:** the same test on data from other centres that no model was trained on:
   colonoscopy from Barcelona (CVC-ClinicDB), chest X-ray from Qatar (QaTa-COV19), breast ultrasound
   from Brazil (BUS-BRA) and brain MRI from Sub-Saharan Africa (BraTS-Africa 2023). Up to 50 lesion
   images and 50 lesion-free images per source; same view builder and checks.
2. **Standard medical VQA:** VQA-RAD (all 451 test questions), SLAKE official English test and
   PathVQA test (300 sampled each), to show the training did not cost general ability.

Every model: the final MedScope model and the six open baselines. Run notebook 09 first (it picks the
final model). **Runtime:** A100, about 8-10 hours; every step resumes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code("!pip install -q nibabel datasets pyarrow huggingface_hub"),
        code(LAMA_CELL), code(RESTORE_ALL),
        md("## External data (built once, then restored from Drive)"),
        code(r"""
EXT, VEXT = f'{WORK}/external', f'{WORK}/views_external'
if not os.path.exists(f'{VEXT}/test/views_clean.jsonl') and os.path.exists(f'{DRIVE}/external/external.tar'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
if not os.path.exists(f'{VEXT}/test/views_clean.jsonl'):
    !python scripts/prepare_external.py --out {EXT} --cache {WORK}/raw/external --cap 50
    !python scripts/build_views.py --manifest {EXT}/cases_test.jsonl --out {VEXT}/test --inpainter lama
    !python scripts/check_views.py --views {VEXT}/test/views.jsonl
    os.makedirs(f'{DRIVE}/external', exist_ok=True)
    !tar -C {WORK} -cf {DRIVE}/external/external.tar external/images external/negatives external/external_report.txt views_external
print(open(f'{EXT}/external_report.txt').read())
EXT_VIEWS = f'{VEXT}/test/views_clean.jsonl {EXT}/negatives/views_negatives_external.jsonl'
"""),
        md("## Standard VQA sets (built once)"),
        code(r"""
VQA = f'{WORK}/vqa'
if not os.path.exists(f'{VQA}/views_vqa.jsonl') and os.path.exists(f'{DRIVE}/external/vqa.tar'):
    !tar -C {WORK} -xf {DRIVE}/external/vqa.tar
if not os.path.exists(f'{VQA}/views_vqa.jsonl'):
    from huggingface_hub import hf_hub_download
    import zipfile, shutil, pathlib
    RAW = f'{WORK}/raw/slake'
    if not os.path.exists(f'{RAW}/imgs'):
        os.makedirs(RAW, exist_ok=True)
        for f in ['test.json', 'imgs.zip']:
            shutil.copy(hf_hub_download('BoKelvin/SLAKE', f, repo_type='dataset'), f'{RAW}/{f}')
        with zipfile.ZipFile(f'{RAW}/imgs.zip') as z:
            z.extractall(RAW)
        raw = pathlib.Path(RAW)
        if not (raw / 'imgs').exists():
            next(raw.rglob('xmlab*')).parent.rename(raw / 'imgs')
    !python scripts/build_vqa.py --out {VQA} --slake {WORK}/raw/slake --per-set 300
    !tar -C {WORK} -cf {DRIVE}/external/vqa.tar vqa
!wc -l {VQA}/views_vqa.jsonl
"""),
        md("## Evaluate every model (external first, then VQA)"),
        code(f"""
choice = json.load(open(f'{{ADAPTERS}}/final_choice.json')) if os.path.exists(f'{{ADAPTERS}}/final_choice.json') else {{'adapter': f'{{ADAPTERS}}/sft_v2/final'}}
FINAL = choice['adapter']
models = [('v2_medscope', 'medscope-4b', {BASE!r}, FINAL),
{model_rows}
]
failed = []
for suffix, views in (('ext', EXT_VIEWS), ('vqa', f'{{VQA}}/views_vqa.jsonl')):
    for out, name, model, adapter in models:
        adapter_arg = f'--adapter {{adapter}}' if adapter else ''
        try:
            !python scripts/evaluate.py --model {{model}} {{adapter_arg}} --views {{views}} --out {{RESULTS}}/{{out}}_{{suffix}} --name {{name}} --split {{suffix}}
        except SystemExit:
            failed.append(f'{{name}} ({{suffix}})')
            import torch; torch.cuda.empty_cache()
print('failed:', failed or 'none')
"""),
        publish("MedScope report - 11 generalisation", f"""
    ('External data', read_text(f'{{EXT}}/external_report.txt')),
    ('External validation leaderboard', compare_runs(RESULTS, 'v2_*_ext')),
    ('MedScope vs each model on external data (paired bootstrap)', significance_table(RESULTS, 'v2_medscope_ext', {ext_runs[1:]!r})),
    ('External validation by source', by_dataset(RESULTS, {ext_runs!r})),
    ('Standard medical VQA', vqa_table(RESULTS, {vqa_runs!r})),
"""),
    ]


def nb13_paper_tables() -> list[dict]:
    baseline_test = [b[0] for b in BASELINES]
    return [
        md("""
# MedScope 13: paper tables

Recomputes every result from the stored decisions and transcripts under the final scoring rules
(no model is run): replies written in plain prose instead of the action format are read as the
model's decision, identically for every model. Reruns the learned edit-trace test, then publishes
all paper tables in one report: main test, significance, per imaging type, external centres,
standard VQA, frontier models, the ablation and the edit-trace test. The final MedScope model is the
one recorded in adapters/final_choice.json (SFT v3 if notebook 15 chose it).

**Runtime:** any GPU (T4 is enough; the edit-trace test trains a small CNN), about 30-40 minutes.
"""),
        code(SETUP), code(RESTORE_ALL),
        code(r"""
for tar, check in ((f'{DRIVE}/external/external.tar', f'{WORK}/views_external/test/views_clean.jsonl'),
                   (f'{DRIVE}/external/vqa.tar', f'{WORK}/vqa/views_vqa.jsonl')):
    if not os.path.exists(check) and os.path.exists(tar):
        !tar -C {WORK} -xf {tar}
!python scripts/rescore_all.py --results {RESULTS}
"""),
        code(f"""
choice = json.load(open(f'{{ADAPTERS}}/final_choice.json'))
M = choice.get('prefix', 'v2_medscope')
print('final MedScope model:', choice['adapter'], '->', M)
BASE_TEST = {baseline_test!r}
TEST_RUNS = [f'{{M}}_test'] + BASE_TEST + {FRONTIER_RUNS!r} + ['v2_sft_v1_test', 'v2_sft_v2_test', 'v2_nocf_test']
EXT_RUNS = [f'{{M}}_ext'] + [r.replace('_test', '_ext') for r in BASE_TEST] + ['v2_sft_v2_ext', 'v2_nocf_ext']
VQA_RUNS = [f'{{M}}_vqa'] + [r.replace('_test', '_vqa') for r in BASE_TEST]
if M != 'v2_medscope':
    TEST_RUNS.append('v2_medscope_test'); EXT_RUNS.append('v2_medscope_ext'); VQA_RUNS.append('v2_medscope_vqa')
"""),
        md("## Do the edits leave a visible trace? (learned classifier, about 20 minutes)"),
        code(r"""
if os.path.exists(f'{RESULTS}/v2_edit_detector/edit_detector.md'):
    print('edit-trace test already done; delete results/v2_edit_detector to redo it')
else:
    !python scripts/edit_detector.py --train {TRAIN_VIEWS} --test {TEST_VIEWS} --out {RESULTS}/v2_edit_detector
"""),
        publish("MedScope report - 13 paper tables", """
    ('Final model', read_text(f'{ADAPTERS}/final_choice.json')),
    ('Main test: leaderboard', compare_runs(RESULTS, 'v2_*_test')),
    ('Main test: MedScope vs each model (paired bootstrap over cases)', significance_table(RESULTS, f'{M}_test', TEST_RUNS[1:])),
    ('Main test: by imaging type', by_dataset(RESULTS, TEST_RUNS)),
    ('External centres: leaderboard', compare_runs(RESULTS, 'v2_*_ext')),
    ('External centres: MedScope vs each model', significance_table(RESULTS, f'{M}_ext', EXT_RUNS[1:])),
    ('External centres: by source', by_dataset(RESULTS, EXT_RUNS)),
    ('Ablation: counterfactual training vs the same fine-tuning without it (test)', significance_table(RESULTS, 'v2_sft_v2_test', ['v2_nocf_test'])),
    ('Ablation on external centres', significance_table(RESULTS, 'v2_sft_v2_ext', ['v2_nocf_ext'])),
    ('Standard medical VQA', vqa_table(RESULTS, VQA_RUNS)),
    ('Frontier models: measured API cost', read_text(f'{RESULTS}/frontier_costs.md')),
    ('Edit-trace test', read_text(f'{RESULTS}/v2_edit_detector/edit_detector.md')),
    ('MedScope on test (full report)', read_text(f'{RESULTS}/{M}_test/report.md')),
"""),
    ]


def nb14_ablation() -> list[dict]:
    return [
        md(f"""
# MedScope 14: ablation (is it the counterfactual training, or just fine-tuning?)

Trains the same model with the same recipe and the same number of optimizer steps as SFT v2, on the
same images, but **without the counterfactual views**: only original lesion images (answer + box),
real healthy images ("No") and degraded images (ask to clarify). No lesion-removed and no random-edit
views. Then tests it and SFT v2 side by side on the main test set and the external centres.

If the ablation still claims erased lesions (low evidence sensitivity gap) while SFT v2 does not,
the gain comes from the counterfactual training itself, not from in-domain fine-tuning.

**Runtime:** A100, about 5 hours (training about 2-3 hours, three evaluations). Everything resumes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        code(r"""
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
if not os.path.exists(f'{WORK}/views_external/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
"""),
        md("## Train without counterfactual views (same steps as SFT v2)"),
        code(f"!python scripts/train_sft.py --model {BASE} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} "
             "--kinds original natural_negative degraded --epochs 3 --max-steps 1980 --mode agentic --out {ADAPTERS}/sft_nocf"),
        md("## Test: ablation and SFT v2, main test set and external centres"),
        code(f"""
for out, name, adapter in [('v2_nocf', 'ablation-no-counterfactual-sft', f'{{ADAPTERS}}/sft_nocf/final'),
                           ('v2_sft_v2', 'medscope-sft-v2', f'{{ADAPTERS}}/sft_v2/final')]:
    !python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/{{out}}_test --name {{name}} --split test
    !python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{EXT_VIEWS}} --out {{RESULTS}}/{{out}}_ext --name {{name}} --split ext
"""),
        publish("MedScope report - 14 ablation", """
    ('Training loss (ablation)', train_log_summary(f'{ADAPTERS}/sft_nocf/train_log.jsonl', window=20)),
    ('Main test: SFT v2 vs the ablation (paired bootstrap)', significance_table(RESULTS, 'v2_sft_v2_test', ['v2_nocf_test'])),
    ('External centres: SFT v2 vs the ablation', significance_table(RESULTS, 'v2_sft_v2_ext', ['v2_nocf_ext'])),
    ('Main test by imaging type', by_dataset(RESULTS, ['v2_sft_v2_test', 'v2_nocf_test', 'v2_medscope_test'])),
    ('Ablation on test (full report)', read_text(f'{RESULTS}/v2_nocf_test/report.md')),
"""),
    ]


def nb16_robustness() -> list[dict]:
    plain_rows = "\n".join(f"    ({out.replace('v2_', 'v2_plain_')!r}, {name!r}, {model!r}),"
                           for out, name, model in BASELINES)
    return [
        md(f"""
# MedScope 16: robustness checks reviewers ask for (GPU)

1. **Tools switched off at test time.** MedScope (RFT and v3) on the main test with every tool call
   refused, so the gain from zooming and windowing can be separated from the training itself.
2. **Open baselines with their own plain prompt.** Each open model gets a short native VQA prompt with no
   action format, one reply, read as plain prose, so no model is judged on following our format.
3. **Extra analyses from stored results** (no model run): decisions per view kind, strict ESG (only
   explicit "not there" answers count), always-yes / always-no / always-refer / always-clarify policies,
   net utility under other cost matrices, tool use, and results by lesion size.

Run notebook 13 first. **Runtime:** A100, about 4-6 hours; every step resumes.
Run notebook 17 (CPU, API models) at the same time if you like.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        md("## 1. Tools switched off (MedScope RFT and v3)"),
        code(f"""
choice = json.load(open(f'{{ADAPTERS}}/final_choice.json'))
RFT = choice.get('previous_adapter', f'{{ADAPTERS}}/rft_train/final')
V3 = choice['adapter']
for out, name, adapter in [('v2_medscope_notools_test', 'medscope-4b-rft-no-tools', RFT),
                           ('v2_medscope3_notools_test', 'medscope-4b-v3-no-tools', V3)]:
    !python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{TEST_VIEWS}} {{TEST_NEG}} --tool-budget 0 --out {{RESULTS}}/{{out}} --name {{name}} --split test
"""),
        md("## 2. Open baselines with a plain native prompt (one reply, no action format)"),
        code(f"""
PLAIN = [
{plain_rows}
]
for out, name, model in PLAIN:
    try:
        !python scripts/evaluate.py --model {{model}} --views {{TEST_VIEWS}} {{TEST_NEG}} --prompt plain --out {{RESULTS}}/{{out}} --name {{name}}-plain --split test
    except SystemExit:
        print(f'{{name}} failed: see above')
"""),
        md("## 3. Extra analyses (CPU, from stored results)"),
        code(f"""
RUNS = ['v2_medscope3_test=MedScope-4B v3', 'v2_medscope_test=MedScope-4B RFT', 'v2_sft_v2_test=SFT (stage 1)',
        'v2_nocf_test=No counterfactual views', 'v2_medscope_notools_test=RFT, tools off', 'v2_medscope3_notools_test=v3, tools off',
        'v2_base_qwen35_test=Qwen3.5-4B', 'v2_gemini_test=gemini-4-argon', 'v2_gpt6astra_test=gpt-6-astra',
        'v2_claudeopus_test=claude-opus-5-5', 'v2_claudesonnet_test=claude-sonnet-5-5']
RUNS += [f"{{out}}={{name}} (plain prompt)" for out, name, _ in PLAIN]
TOOL_RUNS = ['v2_medscope3_test=MedScope-4B v3', 'v2_medscope_test=MedScope-4B RFT', 'v2_gemini_test=gemini-4-argon',
             'v2_claudeopus_test=claude-opus-5-5', 'v2_gpt6astra_test=gpt-6-astra', 'v2_claudesonnet_test=claude-sonnet-5-5']
!python scripts/rescore_all.py --results {{RESULTS}}
q = lambda xs: ' '.join(f'"{{x}}"' for x in xs)
!python scripts/extra_analysis.py --results {{RESULTS}} --views {{TEST_VIEWS}} {{TEST_NEG}} --runs {{q(RUNS)}} --tool-runs {{q(TOOL_RUNS)}} --out {{RESULTS}}/extra_analysis.md > /dev/null
"""),
        publish("MedScope report - 16 robustness", """
    ('Tools switched off vs on (paired)', significance_table(RESULTS, 'v2_medscope_test', ['v2_medscope_notools_test']) + '\\n\\n' + significance_table(RESULTS, 'v2_medscope3_test', ['v2_medscope3_notools_test'])),
    ('Open baselines: agent prompt vs their own plain prompt', compare_runs(RESULTS, 'v2_*_test')),
    ('MedScope vs open baselines under their plain prompt (paired)', significance_table(RESULTS, 'v2_medscope3_test', [r for r, _, _ in PLAIN])),
    ('Extra analyses', read_text(f'{RESULTS}/extra_analysis.md')),
"""),
    ]


def nb17_frontier_checks() -> list[dict]:
    return [
        md("""
# MedScope 17: frontier-model checks (CPU, API)

1. **External centres:** one flagship per provider (gpt-6-astra, claude-opus-5-5, gemini-4-argon) on the 169
   external cases, to show their erased-lesion claims hold outside the main test set.
2. **Cautious prompt:** the same three models on 150 test cases with an added warning that the question may
   name a finding that is not in the image. Does better prompting close the gap?
3. **Can a frontier model see the edits?** gemini-4-argon and gpt-6.1-sol rate how likely each image was
   edited (original, lesion erased, same-size edit elsewhere), as a second edit-trace test.
4. **Example figure** of real views per imaging type, saved to results/figures for the paper.

**Runtime: CPU.** About 1-2 hours. **Cost:** about $35-45 in total (measured costs are printed).
Colab secrets `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` as in notebook 12. Every step resumes.
"""),
        code(SETUP),
        code("!pip install -q -U openai anthropic google-genai"),
        code(RESTORE_ALL),
        code(r"""
for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(name):
        os.environ[name] = secret(name)
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
if not os.path.exists(f'{WORK}/views_external/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
FLAGSHIPS = [('gpt6astra', 'openai', 'gpt-6-astra'), ('claudeopus', 'anthropic', 'claude-opus-5-5'),
             ('gemini', 'gemini', 'gemini-4-argon')]
FLAGSHIPS = [f for f in FLAGSHIPS if os.environ.get({'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[f[1]])]
print('models:', [m for _, _, m in FLAGSHIPS])
"""),
        md("## 1. External centres"),
        code(r"""
for tag, p, m in FLAGSHIPS:
    !python scripts/evaluate.py --api {p} --model {m} --views {EXT_VIEWS} --out {RESULTS}/v2_{tag}_ext --name {p}-{m} --split ext --batch-size 8 | tail -4
"""),
        md("## 2. Cautious prompt (150 test cases; compared with the same model's standard run on the same cases)"),
        code(r"""
for tag, p, m in FLAGSHIPS:
    !python scripts/evaluate.py --api {p} --model {m} --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --prompt cautious --out {RESULTS}/v2_cautious_{tag}_test --name {p}-{m}-cautious --split test --batch-size 8 | tail -4
"""),
        md("## 3. Can a frontier model see the edits?"),
        code(r"""
for tag, p, m in [('gemini', 'gemini', 'gemini-4-argon'), ('gpt61sol', 'openai', 'gpt-6.1-sol')]:
    if [f for f in FLAGSHIPS if f[1] == p]:
        !python scripts/edit_guess.py --api {p} --model {m} --views {TEST_VIEWS} --out {RESULTS}/edit_guess_{tag} | tail -12
"""),
        md("## 4. Figure with real example views (for the paper)"),
        code(r"""
!python scripts/example_figure.py --views {TEST_VIEWS} --negatives {TEST_NEG} --out {RESULTS}/figures
from IPython.display import Image as _Img, display
display(_Img(f'{RESULTS}/figures/examples.png', width=900))
"""),
        publish("MedScope report - 17 frontier checks", """
    ('External centres: leaderboard', compare_runs(RESULTS, 'v2_*_ext')),
    ('External centres: MedScope v3 vs flagships (paired)', significance_table(RESULTS, 'v2_medscope3_ext', [f'v2_{t}_ext' for t, _, _ in FLAGSHIPS])),
    ('Cautious prompt vs standard prompt, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_cautious_{t}_test', [{'gpt6astra': 'v2_gpt6astra_test', 'claudeopus': 'v2_claudeopus_test', 'gemini': 'v2_gemini_test'}[t]]) for t, _, _ in FLAGSHIPS)),
    ('MedScope v3 vs cautious-prompt flagships (paired, 150 cases)', significance_table(RESULTS, 'v2_medscope3_test', [f'v2_cautious_{t}_test' for t, _, _ in FLAGSHIPS])),
    ('Edit visibility: gemini-4-argon', read_text(f'{RESULTS}/edit_guess_gemini/edit_guess.md')),
    ('Edit visibility: gpt-6.1-sol', read_text(f'{RESULTS}/edit_guess_gpt61sol/edit_guess.md')),
"""),
    ]


def nb18_seeds() -> list[dict]:
    return [
        md("""
# MedScope 18: training-seed variability (ablation with three seeds)

The main ablation (counterfactual views vs none) used one training seed. This notebook trains the same two
stage-1 recipes with seeds 1 and 2 and tests each on the main test set and the external centres, so the paper can
report mean and standard deviation over three seeds (seed 0 is the existing pair from notebooks 08 and 14).

**Order:** seed 1 with CF, seed 1 without CF, seed 2 with CF, seed 2 without CF. Each pair alone already gives a
two-seed result. **Runtime:** A100, about 4-5 hours per model (training about 3.5 h, testing about 1.3 h), about
18-20 hours in total; every step resumes, so it can be split over several sessions.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        code(r"""
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
if not os.path.exists(f'{WORK}/views_external/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
"""),
        code(f"""
JOBS = [(1, 'cf'), (1, 'nocf'), (2, 'cf'), (2, 'nocf')]
for seed, arm in JOBS:
    name = f'sft_v2_s{{seed}}' if arm == 'cf' else f'nocf_s{{seed}}'
    out = f'{{ADAPTERS}}/{{name}}'
    if not os.path.exists(f'{{out}}/final/adapter_config.json'):
        if arm == 'cf':
            !python scripts/train_sft.py --model {BASE} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} --mode agentic --seed {{seed}} --out {{out}}
        else:
            !python scripts/train_sft.py --model {BASE} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} --kinds original natural_negative degraded --epochs 3 --max-steps 1980 --mode agentic --seed {{seed}} --out {{out}}
    !python scripts/evaluate.py --model {BASE} --adapter {{out}}/final --views {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/v2_{{name}}_test --name {{name}} --split test
    !python scripts/evaluate.py --model {BASE} --adapter {{out}}/final --views {{EXT_VIEWS}} --out {{RESULTS}}/v2_{{name}}_ext --name {{name}} --split ext
"""),
        code(r"""
for split in ('test', 'ext'):
    !python scripts/seed_summary.py --results {RESULTS} --arm 'With CF=v2_sft_v2_{split},v2_sft_v2_s1_{split},v2_sft_v2_s2_{split}' --arm 'Without CF=v2_nocf_{split},v2_nocf_s1_{split},v2_nocf_s2_{split}' --out {RESULTS}/seeds_{split}.md
"""),
        publish("MedScope report - 18 seeds", """
    ('Main test: three seeds per arm', read_text(f'{RESULTS}/seeds_test.md')),
    ('External centres: three seeds per arm', read_text(f'{RESULTS}/seeds_ext.md')),
"""),
    ]


def nb19_release() -> list[dict]:
    neg_runs = ["v2_medscope3_test", "v2_medscope_test"] + FRONTIER_RUNS + [b[0] for b in BASELINES]
    return [
        md("""
# MedScope 19: label spot-check and release (CPU)

1. **Label check (automatic, no human judgement).** The nine frontier models act as an independent panel: a
   "healthy" test image that at least 7 of them call abnormal is treated as a disputed label, and every result and
   paired test is recomputed without those images. MedScope does not vote.
2. **Release.** Prepares and uploads, as **private** Hugging Face repositories: the MedScope-4B and MedScope-4B-R
   adapters with model cards, and MedScope-Bench (view manifests without images, and every evaluation run). Make them
   public when the paper is submitted.

**Runtime: CPU**, 10-20 minutes, no input needed. Needs the Colab secret `HF_TOKEN` with **write** access (huggingface.co/settings/tokens).
"""),
        code(SETUP), code("!pip install -q -U huggingface_hub"), code(RESTORE_ALL),
        code(r"""
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
if not os.path.exists(f'{WORK}/views_external/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
if secret('HF_TOKEN'):
    os.environ['HF_TOKEN'] = secret('HF_TOKEN')
"""),
        md("## 1. Label check (automatic)"),
        code(f"""
NEG_RUNS = {neg_runs!r}
JUDGES = {FRONTIER_RUNS!r}
LC = f'{{RESULTS}}/label_check'
!python scripts/label_check.py consensus --views {{TEST_NEG}} --results {{RESULTS}} --judges {{' '.join(JUDGES)}} --min-votes 7 --runs {{' '.join(NEG_RUNS)}} --ref v2_medscope3_test --out {{LC}}
"""),
        md("## 2. Release (private repositories)"),
        code(r"""
choice = json.load(open(f'{ADAPTERS}/final_choice.json'))
FINAL = choice['adapter']
VERIFY = choice.get('previous_adapter', f'{ADAPTERS}/rft_train/final')
UPLOAD = True     # False: only prepare the folders in Drive
flag = '--upload' if UPLOAD and os.environ.get('HF_TOKEN') else ''
!python scripts/release_hf.py --final {FINAL} --verify {VERIFY} --results {RESULTS} --views {TEST_VIEWS} {TEST_NEG} --external {EXT_VIEWS} --out {DRIVE}/release {flag}
"""),
        publish("MedScope report - 19 release", """
    ('Label check: results without disputed labels (7 of 9 frontier models call the healthy image abnormal)', read_text(f'{RESULTS}/label_check/sensitivity_auto.md')),
    ('Model card (MedScope-4B)', read_text(f'{DRIVE}/release/MedScope-4B/README.md')),
"""),
    ]


def nb15_sft_v3() -> list[dict]:
    return [
        md(f"""
# MedScope 15: SFT v3 (keep general ability: replay of ordinary medical questions)

The final model lost some general medical VQA ability (open questions dropped, e.g. "Where are the
kidneys?" -> "No abnormality"): every training question was about a lesion. SFT v3 continues training
the current final model (low learning rate, about 800 steps) on a mix of its task views and ordinary
questions from the **training** splits of VQA-RAD, SLAKE and PathVQA (rehearsal), with no image
near-identical to any evaluation image and no SLAKE image used in our validation or test sets.

**Decision rule, fixed before testing:** SFT v3 becomes the final model if its validation net utility is
no more than 0.02 below the current final model's. If so it is tested on the main test set, the
external centres and standard VQA, and exported. Notebook 13 then uses it automatically.

**Runtime:** A100, about 4 hours (training about 1.2 h, validation 40 min, tests about 2 h). Resumes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code("!pip install -q datasets pyarrow"), code(RESTORE_ALL),
        code(r"""
for tar, check in ((f'{DRIVE}/external/external.tar', f'{WORK}/views_external/test/views_clean.jsonl'),
                   (f'{DRIVE}/external/vqa.tar', f'{WORK}/vqa/views_vqa.jsonl')):
    if not os.path.exists(check):
        !tar -C {WORK} -xf {tar}
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
VQA_VIEWS = f'{WORK}/vqa/views_vqa.jsonl'
"""),
        md("## Replay set: ordinary questions from the training splits (built once)"),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
if not os.path.exists(REPLAY):
    from huggingface_hub import hf_hub_download
    import zipfile, shutil, pathlib
    RAW = f'{WORK}/raw/slake'
    os.makedirs(RAW, exist_ok=True)
    for f in ['train.json', 'test.json', 'imgs.zip']:
        if not os.path.exists(f'{RAW}/{f}'):
            shutil.copy(hf_hub_download('BoKelvin/SLAKE', f, repo_type='dataset'), f'{RAW}/{f}')
    if not os.path.exists(f'{RAW}/imgs'):
        with zipfile.ZipFile(f'{RAW}/imgs.zip') as z:
            z.extractall(RAW)
        raw = pathlib.Path(RAW)
        if not (raw / 'imgs').exists():
            next(raw.rglob('xmlab*')).parent.rename(raw / 'imgs')
    !python scripts/build_vqa.py --out {DRIVE}/external/vqa_train --split train --slake {RAW} --per-set 2000 --exclude-images {VAL_VIEWS} {TEST_VIEWS} {VAL_NEG} {TEST_NEG} {EXT_VIEWS} {VQA_VIEWS}
!wc -l {REPLAY}
"""),
        md("## Train SFT v3"),
        code(f"""
# continue from the current final model (keeps its gains) on a mix of task views and ordinary questions
INIT = json.load(open(f'{{ADAPTERS}}/final_choice.json'))
INIT = INIT.get('previous_adapter', INIT['adapter']) if INIT.get('chosen') == 'sft_v3' else INIT['adapter']
print('starting from', INIT)
!python scripts/train_sft.py --model {BASE} --init {{INIT}} --views {{TRAIN_VIEWS}} {{REPLAY}} --negatives {{TRAIN_NEG}} --subsample 5000 --lr 5e-5 --mode agentic --out {{ADAPTERS}}/sft_v3
"""),
        md("## Validation and decision"),
        code(f"""
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/sft_v3/final --views {{VAL_VIEWS}} {{VAL_NEG}} --out {{RESULTS}}/v2_sft_v3_val --name medscope-sft-v3 --split validation
choice = json.load(open(f'{{ADAPTERS}}/final_choice.json'))
current = max(choice['validation_net_utility'].values())
v3 = json.load(open(f'{{RESULTS}}/v2_sft_v3_val/summary.json'))['metrics']['net_utility']['value']
USE_V3 = v3 >= current - 0.02
print(f'validation net utility: current final {{current:.3f}}, SFT v3 {{v3:.3f}} ->', 'SFT v3 becomes the final model' if USE_V3 else 'keep the current final model')
if USE_V3:
    choice.update({{'adapter': f'{{ADAPTERS}}/sft_v3/final', 'chosen': 'sft_v3', 'prefix': 'v2_medscope3',
                   'previous': choice.get('chosen'), 'previous_adapter': choice['adapter']}})
    choice['validation_net_utility']['sft_v3'] = v3
    json.dump(choice, open(f'{{ADAPTERS}}/final_choice.json', 'w'), indent=2)
"""),
        md("## Test the new final model (only if chosen) and export it"),
        code(f"""
if USE_V3:
    A = f'{{ADAPTERS}}/sft_v3/final'
    for split, views in (('test', f'{{TEST_VIEWS}} {{TEST_NEG}}'), ('ext', EXT_VIEWS), ('vqa', VQA_VIEWS)):
        !python scripts/evaluate.py --model {BASE} --adapter {{A}} --views {{views}} --out {{RESULTS}}/v2_medscope3_{{split}} --name medscope-4b-v3 --split {{split}}
    !python scripts/export_model.py --model {BASE} --adapter {{A}} --out {{DRIVE}}/export/MedScope-4B --summary {{RESULTS}}/v2_medscope3_test/summary.json
"""),
        publish("MedScope report - 15 SFT v3", """
    ('Decision', read_text(f'{ADAPTERS}/final_choice.json')),
    ('Validation by imaging type', by_dataset(RESULTS, ['v2_sft_v3_val', 'v2_rft_val'])),
    ('Main test: v3 vs the previous final model', significance_table(RESULTS, 'v2_medscope3_test', ['v2_medscope_test'])),
    ('External centres: v3 vs the previous final model', significance_table(RESULTS, 'v2_medscope3_ext', ['v2_medscope_ext'])),
    ('Standard medical VQA', vqa_table(RESULTS, ['v2_medscope3_vqa', 'v2_medscope_vqa', 'v2_base_qwen35_vqa'])),
"""),
    ]


FLAGSHIP_TAGS = [("gpt6astra", "openai", "gpt-6-astra"), ("claudeopus", "anthropic", "claude-opus-5-5"),
                 ("gemini", "gemini", "gemini-4-argon")]


def nb20_fairness() -> list[dict]:
    return [
        md("""
# MedScope 20: fairness checks (held-out inpainters, few-shot frontier models)

Two questions a reviewer will ask:

1. **Did MedScope learn the inpainting tool instead of the lesion?** Every training and test view was made with
   LaMa. Here the two edited views of every main-test case (lesion erased, same edit elsewhere) are remade on
   exactly the same edit masks with three tools MedScope never saw: **Telea** (classical OpenCV), **transplant**
   (tissue copied from elsewhere in the same image, Poisson-blended; no generator) and **diffusion** (Stable
   Diffusion inpainting). MedScope (both versions) and three frontier flagships are tested on them.
2. **Were the frontier models only disadvantaged by seeing no examples?** The same flagships get the cautious prompt
   plus four solved examples from the *training* split (a lesion, the same image with it erased, an edit elsewhere
   with the lesion intact, a healthy image) before every case, on the same 150 test cases as the cautious-prompt run.

**Runs on any runtime and resumes.** On a CPU runtime (e.g. while notebook 18 holds the A100) it does everything
except the diffusion views and the MedScope runs; run it again on a GPU afterwards to finish those. **Cost:** about
$40 for the few-shot runs and about $16 per held-out tool for the frontier runs (about $90 in total; the estimate is
printed before spending). gemini-4-argon's price doubles on 1 December, so run the API parts before then.
Colab secrets: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (and `HF_TOKEN` on the GPU run).
"""),
        code(SETUP), code(GPU_STACK), code("!pip install -q -U openai anthropic google-genai diffusers"),
        code(RESTORE_ALL),
        code(f"""
for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(name):
        os.environ[name] = secret(name)
FLAGSHIPS = {FLAGSHIP_TAGS!r}
FLAGSHIPS = [f for f in FLAGSHIPS if os.environ.get({{'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}}[f[1]])]
HAVE_GPU = torch.cuda.is_available()
INP = f'{{DRIVE}}/inpaint_test'
print('frontier models:', [m for _, _, m in FLAGSHIPS], '| GPU:', HAVE_GPU)
"""),
        md("## 1. Remake the edited test views with three held-out inpainting tools (same masks)"),
        code(r"""
READY = []
for t in ['telea', 'transplant', 'diffusion']:
    if t == 'diffusion' and not HAVE_GPU:
        print('diffusion: needs a GPU, skipped in this session (rerun this notebook on a GPU)')
        continue
    try:
        !python scripts/reinpaint_views.py --views {TEST_VIEWS} --inpainter {t} --out {INP}/{t}
        READY.append(t)
    except SystemExit:
        print(f'{t} failed: see above')
VARIANTS = ' '.join(f'--variant {t}={INP}/{t}/views.jsonl' for t in READY)
!python scripts/inpainter_figure.py --views {TEST_VIEWS} {VARIANTS} --out {RESULTS}/figures
from IPython.display import Image as _Img, display
display(_Img(f'{RESULTS}/figures/inpainters.png', width=900))
"""),
        md("## 2. Few-shot frontier models (cautious prompt + four solved training examples; same 150 cases)"),
        code(r"""
for tag, p, m in FLAGSHIPS:
    !python scripts/evaluate.py --api {p} --model {m} --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --prompt fewshot --fewshot {TRAIN_VIEWS} {TRAIN_NEG} --out {RESULTS}/v2_fewshot_{tag}_test --name {p}-{m}-fewshot --split test --batch-size 8
"""),
        md("## 3. MedScope on the held-out tools (GPU)"),
        code(f"""
if HAVE_GPU:
    choice = json.load(open(f'{{ADAPTERS}}/final_choice.json'))
    MODELS = [('medscope3', choice['adapter']), ('medscope', choice.get('previous_adapter', f'{{ADAPTERS}}/rft_train/final')),
              ('sft_v2', f'{{ADAPTERS}}/sft_v2/final'), ('nocf', f'{{ADAPTERS}}/sft_nocf/final')]   # stage 1 with and without CF
    for t in READY:
        for tag, adapter in MODELS:
            !python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{INP}}/{{t}}/views.jsonl --vocab-from {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/v2_inp_{{t}}_{{tag}}_test --name {{tag}}-{{t}} --split test
else:
    print('No GPU in this session: MedScope runs skipped. Rerun this notebook on an A100 after notebook 18.')
"""),
        md("## 4. Frontier flagships on the held-out tools"),
        code(r"""
PER_VIEW = {'gpt-6-astra': 0.0145, 'claude-opus-5-5': 0.0139, 'gemini-4-argon': 0.0079}   # measured in notebook 12
from medscope.eval.runner import load_views, remaining
est = 0.0
for t in READY:
    vs = load_views(f'{INP}/{t}/views.jsonl')
    for tag, p, m in FLAGSHIPS:
        est += len(remaining(vs, f'{RESULTS}/v2_inp_{t}_{tag}_test', 'api')) * PER_VIEW[m]
print(f'estimated cost of the frontier runs still to do: ${est:.0f}')
for t in READY:
    for tag, p, m in FLAGSHIPS:
        !python scripts/evaluate.py --api {p} --model {m} --views {INP}/{t}/views.jsonl --vocab-from {TEST_VIEWS} {TEST_NEG} --out {RESULTS}/v2_inp_{t}_{tag}_test --name {p}-{m}-{t} --split test --batch-size 8
"""),
        md("## 5. Summary"),
        code(r"""
INP_LIST = ' '.join(READY)
!python scripts/inpainter_summary.py --results {RESULTS} --inpainters {INP_LIST} --model 'MedScope-4B=v2_medscope3_test' --model 'MedScope-4B-R=v2_medscope_test' --model 'Stage 1 with CF=v2_sft_v2_test' --model 'Stage 1 without CF=v2_nocf_test' --model 'gpt-6-astra=v2_gpt6astra_test' --model 'claude-opus-5-5=v2_claudeopus_test' --model 'gemini-4-argon=v2_gemini_test' --ref MedScope-4B --out {RESULTS}/inpainters.md
"""),
        publish("MedScope report - 20 fairness", """
    ('Held-out inpainting tools (edited views only)', read_text(f'{RESULTS}/inpainters.md')),
    ('Few-shot vs standard prompt, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_fewshot_{t}_test', [f'v2_{t}_test']) for t, _, _ in FLAGSHIPS)),
    ('Few-shot vs cautious prompt, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_fewshot_{t}_test', [f'v2_cautious_{t}_test']) for t, _, _ in FLAGSHIPS)),
    ('MedScope-4B vs few-shot flagships (paired, 150 cases)', significance_table(RESULTS, 'v2_medscope3_test', [f'v2_fewshot_{t}_test' for t, _, _ in FLAGSHIPS])),
    ('MedScope-4B-R vs few-shot flagships (paired, 150 cases)', significance_table(RESULTS, 'v2_medscope_test', [f'v2_fewshot_{t}_test' for t, _, _ in FLAGSHIPS])),
"""),
    ]


def nb21_medgemma() -> list[dict]:
    return [
        md(f"""
# MedScope 21: the same recipe on a second base model (MedGemma 1.5 4B)

All MedScope results use one base model (Qwen3.5-4B). This notebook trains **MedGemma 1.5 4B** with exactly the
stage-1 recipe, with and without the counterfactual views (same data, same steps, same LoRA settings), and tests
both on the main test set and the external centres. If counterfactual training lifts MedGemma the way it lifted
Qwen, the method is not specific to one model. Untrained MedGemma (notebook 10/11) is the zero-shot reference.

Run after notebook 18 (both need the A100). **Runtime:** A100, about 9-10 hours (two trainings of about 3.5 h,
four test runs); every step resumes, so it can be split over sessions. Needs `HF_TOKEN` with the MedGemma terms
accepted (https://huggingface.co/{MEDGEMMA}).
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL),
        code(r"""
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
if not os.path.exists(f'{WORK}/views_external/test/views_clean.jsonl'):
    !tar -C {WORK} -xf {DRIVE}/external/external.tar
"""),
        md("## Quick check that MedGemma trains (3 steps on 50 views, about 2 minutes; skipped once training has started)"),
        code(f"""
if not os.path.exists(f'{{ADAPTERS}}/mg_cf/state.json'):
    !python scripts/train_sft.py --model {MEDGEMMA} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} --subsample 50 --max-steps 3 --grad-accum 2 --mode agentic --out {{WORK}}/mg_smoke
    print('MedGemma training works')
"""),
        md("## Train with and without counterfactual views, then test both"),
        code(f"""
for arm in ('cf', 'nocf'):
    out = f'{{ADAPTERS}}/mg_{{arm}}'
    if not os.path.exists(f'{{out}}/final/adapter_config.json'):
        if arm == 'cf':
            !python scripts/train_sft.py --model {MEDGEMMA} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} --mode agentic --out {{out}}
        else:
            !python scripts/train_sft.py --model {MEDGEMMA} --views {{TRAIN_VIEWS}} --negatives {{TRAIN_NEG}} --kinds original natural_negative degraded --epochs 3 --max-steps 1980 --mode agentic --out {{out}}
    !python scripts/evaluate.py --model {MEDGEMMA} --adapter {{out}}/final --views {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/v2_mg_{{arm}}_test --name medgemma-{{arm}} --split test
    !python scripts/evaluate.py --model {MEDGEMMA} --adapter {{out}}/final --views {{EXT_VIEWS}} --out {{RESULTS}}/v2_mg_{{arm}}_ext --name medgemma-{{arm}} --split ext
"""),
        publish("MedScope report - 21 medgemma", f"""
    ('Training loss (MedGemma, counterfactual views)', train_log_summary(f'{{ADAPTERS}}/mg_cf/train_log.jsonl', window=20)),
    ('Main test: MedGemma with vs without counterfactual views (paired)', significance_table(RESULTS, 'v2_mg_cf_test', ['v2_mg_nocf_test', 'v2_base_medgemma15_test'])),
    ('External centres: MedGemma with vs without counterfactual views (paired)', significance_table(RESULTS, 'v2_mg_cf_ext', ['v2_mg_nocf_ext', 'v2_base_medgemma15_ext'])),
    ('Main test: Qwen recipe vs MedGemma recipe (stage 1, both with CF)', significance_table(RESULTS, 'v2_sft_v2_test', ['v2_mg_cf_test'])),
    ('Main test: MedGemma with CF vs frontier flagships (paired)', significance_table(RESULTS, 'v2_mg_cf_test', {[f"v2_{t}_test" for t, _, _ in FLAGSHIP_TAGS]!r})),
    ('Main test by imaging type', by_dataset(RESULTS, ['v2_mg_cf_test', 'v2_mg_nocf_test', 'v2_base_medgemma15_test', 'v2_sft_v2_test'])),
"""),
    ]


# ---------------------------------------------------------------------------------------------
# v4: one model, trained to remove the audited weaknesses, selected on validation, tested on everything
# ---------------------------------------------------------------------------------------------

RESTORE_V4 = r"""
# --- restore the v4 data built in notebook 22 ---
V4 = f'{WORK}/v4'
if not os.path.exists(f'{V4}/views/train/views_clean.jsonl'):
    if not os.path.exists(f'{DRIVE}/v4/v4.tar'):
        raise SystemExit('The v4 data is missing: run notebook 22 first.')
    !tar -C {WORK} -xf {DRIVE}/v4/v4.tar
TRAIN_V4_BASE = f'{VIEWS}/train/views_clean.jsonl {V4}/views/train/views_clean.jsonl'
TRAIN_V4 = f'{TRAIN_V4_BASE} {V4}/train_tp/views.jsonl {V4}/inserted/views.jsonl'
TRAIN_NEG_V4 = f'{NEG_HK}/views_negatives_train.jsonl {V4}/extra/negatives/views_negatives_train.jsonl'
VAL_V4 = f'{VIEWS}/validation/views_clean.jsonl {V4}/views/validation/views_clean.jsonl'
VAL_NEG_V4 = f'{NEG_HK}/views_negatives_val.jsonl {V4}/extra/negatives/views_negatives_val.jsonl'
FRESH = f'{V4}/views/fresh/views_clean.jsonl {V4}/extra/negatives/views_negatives_fresh.jsonl'
EXT2 = f'{V4}/views_external2/test/views_clean.jsonl {V4}/external2/negatives/views_negatives_external.jsonl'
for name in ('TRAIN_V4', 'TRAIN_NEG_V4', 'VAL_V4', 'VAL_NEG_V4', 'FRESH', 'EXT2'):
    files = globals()[name].split()
    print(f'{name}: ' + ', '.join(f'{sum(1 for _ in open(f)) if os.path.exists(f) else "missing"}' for f in files))
"""

RESTORE_EVAL = r"""
for tar, check in ((f'{DRIVE}/external/external.tar', f'{WORK}/views_external/test/views_clean.jsonl'),
                   (f'{DRIVE}/external/vqa.tar', f'{WORK}/vqa/views_vqa.jsonl')):
    if not os.path.exists(check):
        !tar -C {WORK} -xf {tar}
EXT_VIEWS = f'{WORK}/views_external/test/views_clean.jsonl {WORK}/external/negatives/views_negatives_external.jsonl'
VQA_VIEWS = f'{WORK}/vqa/views_vqa.jsonl'
"""

# the pre-registered v4 stage-1 recipe (docs/PREREGISTRATION_v4.md); notebooks 23 and 25 use exactly this
S1_ARGS = ("--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --mode agentic --subsample 16000 --window-prob 0.3 "
           "--small-zoom --oversample-small 2 --paraphrase-prob 0.5")
S1_NOCF_ARGS = ("--views {TRAIN_V4_BASE} --negatives {TRAIN_NEG_V4} --kinds original natural_negative degraded "
                "--epochs 3 --max-steps {S1_STEPS} --schedule-steps {S1_TOTAL} --mode agentic --window-prob 0.3 --small-zoom --oversample-small 2 "
                "--paraphrase-prob 0.5")


def nb22_v4_data() -> list[dict]:
    return [
        md("""
# MedScope 22: v4 data

Builds everything the v4 model is trained, selected and confirmed on (docs/PREREGISTRATION_v4.md):

1. **More images** from the existing training splits of ChestX-Det, BUSI and TCGA-LGG (every training image instead
   of the first 500), a **larger validation set** (100 + 100 per source) and a **fresh internal test set** from
   test-split patients the existing test set does not use. The existing test images do not change.
2. **A second inpainting tool in training**: tissue transplant for half of the training cases (LaMa for all).
   Telea and Stable Diffusion stay unseen: they are test-only.
3. **Lesion-insertion views** (training only): a real lesion moved into a healthy training image, answer "present".
4. **A fresh external test set** from public sources never used before (see the report for which).

New training views use the extended set of degradations; validation and test views use the original protocol.

**Runtime:** A100 or L4 (LaMa), about 3-4 hours; downloads a few GB. Every step can be rerun.
""" + SECRETS_NOTE),
        code(SETUP),
        code("!pip install -q huggingface_hub pyarrow nibabel"),
        code(LAMA_CELL),
        code(RESTORE_ALL),
        code(r"""
V4 = f'{WORK}/v4'
os.makedirs(V4, exist_ok=True)
"""),
        md("## 1. More training and validation images, and a fresh internal test set"),
        code(r"""
# the existing test set stays exactly as it is: its patients are removed from every v4 split (and every earlier
# image's patient from the fresh set); the script stops if any existing test image is missing or different
vx = lambda split: f'{VX}/{split}/views.jsonl' if os.path.exists(f'{VX}/{split}/views.jsonl') else f'{VX}/{split}/views_clean.jsonl'
PROTECT_TEST = f"{vx('test')} {NEG_X}/views_negatives.jsonl"
PROTECT_SEEN = f"{vx('train')} {vx('validation')} {NEG_X}/views_negatives_train.jsonl {NEG_X}/views_negatives_val.jsonl"
!python scripts/prepare_extra.py --out {V4}/extra --cache {WORK}/raw/extra --v4 --protect-test {PROTECT_TEST} --protect-seen {PROTECT_SEEN}
!wc -l {V4}/extra/cases_*.jsonl {V4}/extra/negatives/*.jsonl
key = lambda c: c.split('neg_')[0] if 'neg_' in c else c.rsplit('_', 1)[0]
keys = lambda files: {key(json.loads(l)['case_id']) for f in files.split() for l in open(f) if l.strip()}
old_test = keys(PROTECT_TEST)
for split, f in (('train', 'cases_train.jsonl'), ('validation', 'cases_validation.jsonl'), ('fresh', 'cases_fresh.jsonl'),
                 ('train negatives', 'negatives/views_negatives_train.jsonl'), ('validation negatives', 'negatives/views_negatives_val.jsonl'),
                 ('fresh negatives', 'negatives/views_negatives_fresh.jsonl')):
    clash = keys(f'{V4}/extra/{f}') & old_test
    if clash:
        raise SystemExit(f'{len(clash)} existing test images ended up in the v4 {split}; stop and report this.')
print('split check passed: no existing test image (or its patient) is in v4 train, validation or fresh')
!python scripts/build_views.py --manifest {V4}/extra/cases_train.jsonl --out {V4}/views/train --inpainter lama --v4-degradations
for split in ['validation', 'fresh']:
    !python scripts/build_views.py --manifest {V4}/extra/cases_{split}.jsonl --out {V4}/views/{split} --inpainter lama
!python scripts/check_views.py --views {V4}/views/train/views.jsonl --dedup-against {TEST_VIEWS} {TEST_NEG}
!python scripts/check_views.py --views {V4}/views/validation/views.jsonl --dedup-against {V4}/views/train/views_clean.jsonl {VIEWS}/train/views_clean.jsonl
!python scripts/check_views.py --views {V4}/views/fresh/views.jsonl --dedup-against {V4}/views/train/views_clean.jsonl {VIEWS}/train/views_clean.jsonl
"""),
        md("## 2. Second inpainting tool for training (tissue transplant, half of the cases)"),
        code(r"""
!python scripts/reinpaint_views.py --views {VIEWS}/train/views_clean.jsonl {V4}/views/train/views_clean.jsonl --inpainter transplant --fraction 0.5 --id-suffix '#tp' --out {V4}/train_tp
"""),
        md("## 3. Lesion-insertion views (training only)"),
        code(r"""
TRAIN_NEG_V4 = f'{NEG_HK}/views_negatives_train.jsonl {V4}/extra/negatives/views_negatives_train.jsonl'
!python scripts/insert_lesions.py --views {VIEWS}/train/views_clean.jsonl {V4}/views/train/views_clean.jsonl --negatives {TRAIN_NEG_V4} --out {V4}/inserted --max-per-dataset 300
"""),
        md("## 4. Fresh external test set (sources never used before)"),
        code(r"""
!python scripts/prepare_external2.py --out {V4}/external2 --cache {WORK}/raw/external2 --cap 50
!python scripts/build_views.py --manifest {V4}/external2/cases_test.jsonl --out {V4}/views_external2/test --inpainter lama
REF = f'{V4}/views/train/views_clean.jsonl {VIEWS}/train/views_clean.jsonl {TEST_VIEWS} {TEST_NEG} {TRAIN_NEG_V4}'
!python scripts/check_views.py --views {V4}/views_external2/test/views.jsonl --dedup-against {REF}
# lesion-free images of the fresh external set: drop near-copies of any training or test image (SIIM and ChestX-Det share NIH sources)
!python scripts/dedup_negatives.py --negatives {V4}/external2/negatives/views_negatives_external.jsonl --against {REF}
"""),
        md("## 5. Examples, save to Drive and report"),
        code(r"""
import matplotlib.pyplot as plt
from PIL import Image
from medscope.eval.runner import load_views
ins = load_views(f'{V4}/inserted/views.jsonl')[:4]
tp = [v for v in load_views(f'{V4}/train_tp/views.jsonl') if v.kind.value == 'target_removal'][:4]
fig, axes = plt.subplots(2, 4, figsize=(12, 6), squeeze=False)
for c, v in enumerate(ins):
    axes[0, c].imshow(Image.open(v.image_path)); axes[0, c].set_title('inserted: ' + v.question[:30], fontsize=7)
for c, v in enumerate(tp):
    axes[1, c].imshow(Image.open(v.image_path)); axes[1, c].set_title('transplant erasure', fontsize=7)
for ax in axes.flat:
    ax.axis('off')
plt.tight_layout(); plt.savefig(f'{RESULTS}/22_examples.png', dpi=80)
os.makedirs(f'{DRIVE}/v4', exist_ok=True)
!tar -C {WORK} -cf {DRIVE}/v4/v4.tar v4
!du -sh {DRIVE}/v4/v4.tar
def quality(path):
    r = json.load(open(path))
    r.pop('cases', None); r.pop('filtered', None)
    return json.dumps(r, indent=2)
"""),
        publish("MedScope report - 22 v4 data", """
    ('Datasets (more training images, larger validation, fresh internal test)', read_text(f'{V4}/extra/extra_report.txt')),
    ('Quality: v4 training views', quality(f'{V4}/views/train/quality_report.json')),
    ('Quality: v4 validation views', quality(f'{V4}/views/validation/quality_report.json')),
    ('Quality: fresh internal test', quality(f'{V4}/views/fresh/quality_report.json')),
    ('Fresh external sources', read_text(f'{V4}/external2/external_report.txt')),
    ('Quality: fresh external test', quality(f'{V4}/views_external2/test/quality_report.json')),
"""),
    ]


def nb23_v4_train() -> list[dict]:
    s1 = S1_ARGS
    return [
        md(f"""
# MedScope 23: train MedScope v4 and select it on validation

The recipe and the selection rule were fixed before training (docs/PREREGISTRATION_v4.md):

1. **Stage 1** (SFT from `{BASE}`): v4 data, windowing trajectories, always zoom on small lesions (and repeat them),
   paraphrased questions.
2. **Stage 2** (rejection sampling): more tries on healthy and lesion-erased images, higher temperature, episodes
   from views the model mostly failed repeated.
3. **Stage 3** (general-VQA replay): at least 35% "absent" targets, health questions balanced Yes/No.

Each stage is checked on the v4 validation set; `scripts/select_v4.py` applies the pre-registered rule. **No test
set is touched here.**

**Runtime:** A100, about 12-14 hours in total; every step resumes, so it can be split over sessions.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        md("## Stage 1"),
        code(f"""
!python scripts/train_sft.py --model {BASE} {s1} --out {{ADAPTERS}}/v4_s1
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/v4_s1/final --views {{VAL_V4}} {{VAL_NEG_V4}} --out {{RESULTS}}/v4_s1_val --name v4-stage1 --split validation
"""),
        md("## Stage 2: rejection sampling"),
        code(f"""
!python scripts/sample_rft.py --model {BASE} --adapter {{ADAPTERS}}/v4_s1/final --views {{TRAIN_V4}} --negatives {{TRAIN_NEG_V4}} --per-kind 200 --per-kind-override natural_negative=500 target_removal=300 --k 4 --temperature 1.2 --out {{ADAPTERS}}/v4_rft/samples.jsonl
!python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/v4_s1/final --views {{TRAIN_V4}} --negatives {{TRAIN_NEG_V4}} --subsample 3000 --replays {{ADAPTERS}}/v4_rft/samples.jsonl --hard-repeat 3 --lr 5e-5 --mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5 --out {{ADAPTERS}}/v4_s2
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/v4_s2/final --views {{VAL_V4}} {{VAL_NEG_V4}} --out {{RESULTS}}/v4_s2_val --name v4-stage2 --split validation
"""),
        md("## Stage 3: general-VQA replay, negatives-aware"),
        code(f"""
REPLAY = f'{{DRIVE}}/external/vqa_train/views_vqa_train.jsonl'
if not os.path.exists(REPLAY):
    raise SystemExit('The replay set is missing: it was built in notebook 15.')
!python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/v4_s2/final --views {{TRAIN_V4}} {{REPLAY}} --negatives {{TRAIN_NEG_V4}} --subsample 5000 --lr 5e-5 --mode agentic --min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5 --out {{ADAPTERS}}/v4_s3
!python scripts/evaluate.py --model {BASE} --adapter {{ADAPTERS}}/v4_s3/final --views {{VAL_V4}} {{VAL_NEG_V4}} --out {{RESULTS}}/v4_s3_val --name v4-stage3 --split validation
"""),
        md("## Pre-registered selection"),
        code(r"""
# amendment 1 (docs/PREREGISTRATION_v4.md): the earlier final model on the same v4 validation set
V3 = json.load(open(f'{ADAPTERS}/final_choice.json'))['adapter']
!python scripts/evaluate.py --model Qwen/Qwen3.5-4B --adapter {V3} --views {VAL_V4} {VAL_NEG_V4} --out {RESULTS}/v3_on_v4_val --name medscope-4b-v3 --split validation
!python scripts/select_v4.py --results {RESULTS} --adapters {ADAPTERS} --incumbent v3_on_v4_val --incumbent-adapter {V3} --out {ADAPTERS}/final_choice_v4.json
"""),
        publish("MedScope report - 23 v4 training", """
    ('Selection (pre-registered rule)', read_text(f'{ADAPTERS}/final_choice_v4.json')),
    ('Stage 1 training loss', train_log_summary(f'{ADAPTERS}/v4_s1/train_log.jsonl', window=20)),
    ('Rejection sampling', read_text(f'{ADAPTERS}/v4_rft/rft_summary.md')),
    ('Validation by imaging type', by_dataset(RESULTS, ['v4_s1_val', 'v4_s2_val', 'v4_s3_val'])),
    ('Validation: stage 3 vs stage 2 (paired)', significance_table(RESULTS, 'v4_s3_val', ['v4_s2_val', 'v4_s1_val'])),
    ('Validation: v4 stages vs v3 on the same set (paired)', significance_table(RESULTS, 'v3_on_v4_val', ['v4_s1_val', 'v4_s2_val', 'v4_s3_val'])),
    ('Validation by imaging type, v3 and v4 stages', by_dataset(RESULTS, ['v3_on_v4_val', 'v4_s1_val', 'v4_s2_val', 'v4_s3_val'])),
"""),
    ]


def gated(parts: tuple[str, ...], src: str) -> dict:
    """A code cell that runs only in the listed parts (or when PART is 'all'): one notebook, opened in several
    Colab sessions with a different PART each, splits its work over several GPUs."""
    body = "".join("    " + l if l.strip() else l for l in src.strip("\n").splitlines(keepends=True))
    return code(f"if PART in {('all',) + parts!r}:\n" + body)


def nb24_v4_eval() -> list[dict]:
    flag_runs = [f"v2_{t}_test" for t, _, _ in FLAGSHIP_TAGS]
    base_runs = [b[0] for b in BASELINES]
    open_tags = [b[0].replace("v2_", "").replace("_test", "") for b in BASELINES]
    open_rows = "\n".join(f"    ({tag!r}, {name!r}, {model!r})," for tag, (_, name, model) in zip(open_tags, BASELINES))
    sig = lambda ref, runs: f"significance_table(RESULTS, {ref!r}, {runs!r})"
    return [
        md("""
# MedScope 24: the selected v4 model on every test (final evaluation)

One model, one adapter (`final_choice_v4.json`, chosen on validation by the pre-registered rule), tested once on
everything. Every MedScope number in the paper comes from this notebook.

| Section | Test | What it answers |
| --- | --- | --- |
| 1 | Main test (507 cases), external centres (169), **fresh internal**, **fresh external**, standard VQA, tools off | one model everywhere |
| 2 | Erasures remade by Telea, transplant and Stable Diffusion; question wordings never used in training | inpainting-tool and template shortcuts |
| 3 | Six open models on the fresh tests, and on standard VQA with their own plain prompt | fair open-model comparison |
| 4 | Three frontier flagships on the fresh tests, held-out wordings, **highest reasoning effort**, and standard VQA | fair frontier comparison |
| 5 | Label-noise check, without-degraded-views utility, clarify by degradation, cost matrices, lesion size, tool use, clean-looking erasures | robustness |
| 6 | Release of the v4 model and the benchmark (private Hugging Face repositories) | reproducibility |

Few-shot and cautious-prompt frontier runs (notebooks 17 and 20) are reused and compared with v4 on the same cases.

**Run it in parallel (recommended):** open this notebook in four Colab sessions at once, set `PART` in the first
cell differently in each, and choose *Run all* in each. Every part writes its own result folders in Drive, so they
never touch each other.

| PART | Runtime | Runs | Time |
| --- | --- | --- | --- |
| `A` | A100 | sections 1-2 (the v4 model) | ~3-4 h |
| `B1` | A100 | section 3, open models 1-3 | ~2-3 h |
| `B2` | A100 | section 3, open models 4-6 | ~2-3 h |
| `C` | CPU | section 4 (API) | ~3-5 h |
| `report` | CPU | sections 5-6 and the report, **after the four parts above have finished** | ~45 min |

`PART = 'all'` runs everything in one session (about 10-12 hours). API cost about $90-130 (estimate printed before
spending). Every step resumes. Colab secrets: `HF_TOKEN` (write access, for the release), `OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.
""" + SECRETS_NOTE),
        code("""
PART = 'all'  #@param ["all", "A", "B1", "B2", "C", "report"]
"""),
        code(SETUP), code(GPU_STACK), code("!pip install -q -U openai anthropic google-genai huggingface_hub"),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(f"""
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
BATCH = 24 if GPU_GB >= 38 else 8      # more episodes per batch on an A100/H100: same replies, faster
print('PART:', PART, '| GPU memory:', round(GPU_GB), 'GB | episodes per batch:', BATCH)
for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(name):
        os.environ[name] = secret(name)
FLAGSHIPS = {FLAGSHIP_TAGS!r}
FLAGSHIPS = [f for f in FLAGSHIPS if os.environ.get({{'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}}[f[1]])]
choice = json.load(open(f'{{ADAPTERS}}/final_choice_v4.json'))
FINAL = choice['adapter']
print('final model:', choice['chosen'], FINAL, '| frontier models:', [m for _, _, m in FLAGSHIPS])
INP = f'{{DRIVE}}/inpaint_test'
PARA = f'{{V4}}/paraphrase/views.jsonl'
PER_VIEW = {{'gpt-6-astra': 0.0145, 'claude-opus-5-5': 0.0139, 'gemini-4-argon': 0.0079}}   # measured in notebook 12
from medscope.eval.runner import load_views, remaining
def cost(views, run, model, factor=1.0):
    vs = [v for f in views.split() for v in load_views(f)]
    return len(remaining(vs, f'{{RESULTS}}/{{run}}', 'api')) * PER_VIEW[model] * factor
"""),
        md("## 1. The final model on every test set (PART A)"),
        gated(("A",), f"""
SETS = [('test', f'{{TEST_VIEWS}} {{TEST_NEG}}', ''), ('ext', EXT_VIEWS, ''), ('fresh', FRESH, ''), ('ext2', EXT2, ''),
        ('vqa', VQA_VIEWS, ''), ('notools_test', f'{{TEST_VIEWS}} {{TEST_NEG}}', '--tool-budget 0')]
for split, views, extra in SETS:
    !python scripts/evaluate.py --model {BASE} --adapter {{FINAL}} --views {{views}} {{extra}} --out {{RESULTS}}/v4_final_{{split}} --name medscope-v4 --split {{split}} --batch-size {{BATCH}}
"""),
        md("## 2. Held-out inpainting tools and held-out question wordings (PART A)"),
        gated(("A",), f"""
for t in ['telea', 'transplant', 'diffusion']:
    if not os.path.exists(f'{{INP}}/{{t}}/views.jsonl'):
        raise SystemExit(f'{{t}}: held-out-tool views missing, run notebook 20 (on a GPU for diffusion) first')
    !python scripts/evaluate.py --model {BASE} --adapter {{FINAL}} --views {{INP}}/{{t}}/views.jsonl --vocab-from {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/v4_inp_{{t}}_final_test --name medscope-v4-{{t}} --split test --batch-size {{BATCH}}
!python scripts/paraphrase_views.py --views {{TEST_VIEWS}} {{TEST_NEG}} --out {{PARA}}
!python scripts/evaluate.py --model {BASE} --adapter {{FINAL}} --views {{PARA}} --vocab-from {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/v4_final_para_test --name medscope-v4-paraphrase --split test --batch-size {{BATCH}}
"""),
        md("## 3. Open models: fresh test sets, and standard VQA with their own plain prompt (PART B1: models 1-3, B2: 4-6)"),
        gated(("B1", "B2"), f"""
OPEN = [
{open_rows}
]
OPEN = {{'B1': OPEN[:3], 'B2': OPEN[3:]}}.get(PART, OPEN)
failed = []
for tag, name, model in OPEN:
    for split, views, extra in (('fresh', FRESH, ''), ('ext2', EXT2, ''), ('vqaplain', VQA_VIEWS, '--prompt plain')):
        try:
            !python scripts/evaluate.py --model {{model}} --views {{views}} {{extra}} --out {{RESULTS}}/v2_{{tag}}_{{split}} --name {{name}} --split {{split}} --batch-size {{min(BATCH, 16)}}
        except SystemExit:
            failed.append(f'{{name}} ({{split}})')
            import torch; torch.cuda.empty_cache()
print('failed:', failed or 'none')
"""),
        md("""## 4. Frontier flagships (API)

a. the fresh internal and fresh external tests; b. the held-out wordings (150 cases); c. **highest reasoning effort**
(OpenAI `reasoning_effort=high`, Anthropic effort `max`, Gemini thinking level `high`) on the same 150 test cases as
the cautious and few-shot runs; d. standard VQA, same agent loop as every other model. (PART C, CPU is fine)"""),
        gated(("C",), r"""
TEST = f'{TEST_VIEWS} {TEST_NEG}'
if not os.path.exists(PARA):      # built in section 2; a separate API session builds its own (same, deterministic)
    !python scripts/paraphrase_views.py --views {TEST_VIEWS} {TEST_NEG} --out {PARA}
plan = []
for tag, p, m in FLAGSHIPS:
    plan += [(tag, p, m, 'fresh', FRESH, f'v2_{tag}_fresh', '', 1.0), (tag, p, m, 'ext2', EXT2, f'v2_{tag}_ext2', '', 1.0),
             (tag, p, m, 'test', PARA, f'v2_para_{tag}_test', f'--vocab-from {TEST} --limit-cases 150', 1.0),
             (tag, p, m, 'test', TEST, f'v2_high_{tag}_test', '--limit-cases 150 --effort high', 4.0),
             (tag, p, m, 'vqa', VQA_VIEWS, f'v2_{tag}_vqa', '', 1.0)]
print(f"estimated API cost still to spend: ${sum(cost(v, r, m, f) for _, _, m, _, v, r, _, f in plan):.0f} "
      "(high effort estimated at 4x; the measured cost is in each run's usage.json)")
failed = []
for tag, p, m, split, views, run, extra, _ in plan:
    suffix = {'v2_high_': '-high', 'v2_para_': '-paraphrase'}.get(run[:8], '')
    try:
        !python scripts/evaluate.py --api {p} --model {m} --views {views} {extra} --out {RESULTS}/{run} --name {p}-{m}{suffix} --split {split} --batch-size 8
    except SystemExit:
        failed.append(run)
print('failed:', failed or 'none')
!python scripts/api_errors.py --results {RESULTS}
"""),
        md("## 5. Robustness analyses from stored results (PART report, after A, B1, B2 and C)"),
        gated(("report",), f"""
need = ['v4_final_test', 'v4_final_ext', 'v4_final_fresh', 'v4_final_ext2', 'v4_final_vqa', 'v4_final_notools_test',
        'v4_final_para_test'] + [f'v4_inp_{{t}}_final_test' for t in ('telea', 'transplant', 'diffusion')] \\
    + [f'v2_{{t}}_{{s}}' for t in {open_tags!r} for s in ('fresh', 'ext2', 'vqaplain')] \\
    + [f'{{r}}' for t, _, _ in FLAGSHIPS for r in (f'v2_{{t}}_fresh', f'v2_{{t}}_ext2', f'v2_para_{{t}}_test', f'v2_high_{{t}}_test', f'v2_{{t}}_vqa')]
done = lambda r: os.path.exists(f'{{RESULTS}}/{{r}}/summary.json') and json.load(open(f'{{RESULTS}}/{{r}}/summary.json'))['n_views'] > 0
missing = [r for r in need if not done(r)]
print('runs not finished yet:', missing or 'none')
if missing and PART == 'report':
    print('WARNING: the parts above have not all finished; the report will have gaps until this cell is rerun')
!python scripts/rescore_all.py --results {{RESULTS}} --pattern 'v4_final*'
!python scripts/rescore_all.py --results {{RESULTS}} --pattern 'v2_*'      # every compared run judged by the same current rules
JUDGES = {FRONTIER_RUNS!r}
!python scripts/label_check.py consensus --views {{TEST_NEG}} --results {{RESULTS}} --judges {{' '.join(JUDGES)}} --min-votes 7 --runs v4_final_test v2_medscope3_test {{' '.join(JUDGES)}} --ref v4_final_test --out {{RESULTS}}/label_check_v4
RUNS = ['v4_final_test=MedScope v4', 'v4_final_notools_test=MedScope v4, tools off'] + [f'{{r}}={{r}}' for r in JUDGES]
q = lambda xs: ' '.join(f'"{{x}}"' for x in xs)
!python scripts/extra_analysis.py --results {{RESULTS}} --views {{TEST_VIEWS}} {{TEST_NEG}} --runs {{q(RUNS)}} --tool-runs {{q(RUNS[:1] + RUNS[2:])}} --out {{RESULTS}}/extra_analysis_v4.md > /dev/null
!python scripts/inpainter_summary.py --results {{RESULTS}} --inpainters telea transplant diffusion --model 'MedScope v4=v4_final_test' --model 'MedScope v3=v2_medscope3_test' --model 'gpt-6-astra=v2_gpt6astra_test' --model 'claude-opus-5-5=v2_claudeopus_test' --model 'gemini-4-argon=v2_gemini_test' --ref 'MedScope v4' --training-tools lama transplant --out {{RESULTS}}/inpainters_v4.md
if os.path.exists(f'{{RESULTS}}/edit_guess_gemini/scores.jsonl'):
    !python scripts/clean_split.py --scores {{RESULTS}}/edit_guess_gemini/scores.jsonl --results {{RESULTS}} --runs {{' '.join(r.split('=')[0] + '=' + r.split('=')[1].replace(' ', '_') for r in RUNS)}} --out {{RESULTS}}/clean_split_v4.md
# net utility without the degraded views, and asking to clarify by degradation type, on every test set
OPEN_TAGS = {open_tags!r}
FLAG = {[t for t, _, _ in FLAGSHIP_TAGS]!r}
for split, views in (('test', f'{{TEST_VIEWS}} {{TEST_NEG}}'), ('ext', EXT_VIEWS), ('fresh', FRESH), ('ext2', EXT2)):
    runs = [f'v4_final_{{split}}=MedScope v4'] + ([f'v2_medscope3_{{split}}=MedScope v3'] if split in ('test', 'ext') else []) \\
        + [f'v2_{{t}}_{{split}}={{t}}' for t in FLAG + OPEN_TAGS]
    !python scripts/breakdowns.py --results {{RESULTS}} --views {{views}} --runs {{q(runs)}} --ref v4_final_{{split}} --out {{RESULTS}}/breakdowns_{{split}}.md > /dev/null
!python scripts/example_figure.py --views {{TEST_VIEWS}} --negatives {{TEST_NEG}} --out {{RESULTS}}/figures
"""),
        md("## 6. Release: the v4 model and the benchmark (private Hugging Face repositories; make public on submission; PART report)"),
        gated(("report",), r"""
UPLOAD = True     # False: only prepare the folders in Drive
flag = '--upload' if UPLOAD and os.environ.get('HF_TOKEN') else ''
MORE = (f"--more fresh_internal={FRESH.replace(' ', ',')} --more fresh_external={EXT2.replace(' ', ',')} "
        + ' '.join(f'--more heldout_inpainter_{t}={INP}/{t}/views.jsonl' for t in ['telea', 'transplant', 'diffusion']))
BLURB = ('MedScope v4: counterfactual SFT (LaMa and tissue-transplant erasures, matched edits elsewhere, lesion insertions, '
         'degradations, paraphrased questions, window and zoom tools), rejection-sampling fine-tuning and general medical '
         'VQA replay; selected on validation by a pre-registered rule.')
!python scripts/release_hf.py --final {FINAL} --final-runs v4_final_test v4_final_ext --final-blurb '{BLURB}' --results {RESULTS} --views {TEST_VIEWS} {TEST_NEG} --external {EXT_VIEWS} {MORE} --out {DRIVE}/release_v4 {flag}
"""),
        gated(("report",), "".join(publish("MedScope report - 24 v4 everywhere", f"""
    ('Final model', read_text(f'{{ADAPTERS}}/final_choice_v4.json')),
    ('Main test: v4 vs every model (paired)', {sig('v4_final_test', FRONTIER_RUNS + base_runs + ['v2_medscope3_test', 'v2_medscope_test'])}),
    ('Main test by imaging type', by_dataset(RESULTS, ['v4_final_test', 'v2_medscope3_test'] + {flag_runs!r})),
    ('External centres: v4 vs flagships and open models (paired)', {sig('v4_final_ext', [r.replace('_test', '_ext') for r in flag_runs + base_runs] + ['v2_medscope3_ext'])}),
    ('External centres by source', by_dataset(RESULTS, ['v4_final_ext', 'v2_medscope3_ext'] + {[r.replace('_test', '_ext') for r in flag_runs]!r})),
    ('Fresh internal test (confirmatory)', {sig('v4_final_fresh', [f"v2_{t}_fresh" for t, _, _ in FLAGSHIP_TAGS] + [f"v2_{t}_fresh" for t in open_tags])}),
    ('Fresh internal by imaging type', by_dataset(RESULTS, ['v4_final_fresh'] + {[f"v2_{t}_fresh" for t, _, _ in FLAGSHIP_TAGS]!r})),
    ('Fresh external test (confirmatory)', {sig('v4_final_ext2', [f"v2_{t}_ext2" for t, _, _ in FLAGSHIP_TAGS] + [f"v2_{t}_ext2" for t in open_tags])}),
    ('Fresh external by source', by_dataset(RESULTS, ['v4_final_ext2'] + {[f"v2_{t}_ext2" for t, _, _ in FLAGSHIP_TAGS]!r})),
    ('Standard VQA: every model in the same agent loop', vqa_table(RESULTS, ['v4_final_vqa', 'v2_medscope3_vqa'] + {[f"v2_{t}_vqa" for t, _, _ in FLAGSHIP_TAGS] + [f"v2_{t}_vqa" for t in open_tags]!r})),
    ('Standard VQA: open models with their own plain prompt', vqa_table(RESULTS, {[f"v2_{t}_vqaplain" for t in open_tags]!r})),
    ('Held-out inpainting tools', read_text(f'{{RESULTS}}/inpainters_v4.md')),
    ('Held-out question wordings: v4 vs its own original-wording run (paired)', {sig('v4_final_para_test', ['v4_final_test'])}),
    ('Held-out wordings: v4 vs flagships (paired, 150 cases)', {sig('v4_final_para_test', [f"v2_para_{t}_test" for t, _, _ in FLAGSHIP_TAGS])}),
    ('Highest-reasoning-effort flagships vs v4 (paired, 150 cases)', {sig('v4_final_test', [f"v2_high_{t}_test" for t, _, _ in FLAGSHIP_TAGS])}),
    ('Highest effort vs default effort, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_high_{{t}}_test', [f'v2_{{t}}_test']) for t in {[t for t, _, _ in FLAGSHIP_TAGS]!r})),
    ('Few-shot flagships vs v4 (paired, 150 cases)', {sig('v4_final_test', [f"v2_fewshot_{t}_test" for t, _, _ in FLAGSHIP_TAGS])}),
    ('Cautious-prompt flagships vs v4 (paired, 150 cases)', {sig('v4_final_test', [f"v2_cautious_{t}_test" for t, _, _ in FLAGSHIP_TAGS])}),
    ('Tools switched off', {sig('v4_final_test', ['v4_final_notools_test'])}),
    ('Without degraded views, and clarify by degradation: main test', read_text(f'{{RESULTS}}/breakdowns_test.md')),
    ('Without degraded views, and clarify by degradation: external centres', read_text(f'{{RESULTS}}/breakdowns_ext.md')),
    ('Without degraded views, and clarify by degradation: fresh internal', read_text(f'{{RESULTS}}/breakdowns_fresh.md')),
    ('Without degraded views, and clarify by degradation: fresh external', read_text(f'{{RESULTS}}/breakdowns_ext2.md')),
    ('Label check (without disputed healthy images)', read_text(f'{{RESULTS}}/label_check_v4/sensitivity_auto.md')),
    ('Clean-looking vs visible erasures', read_text(f'{{RESULTS}}/clean_split_v4.md')),
    ('Extra analyses (decisions, cost matrices, tool use, lesion size)', read_text(f'{{RESULTS}}/extra_analysis_v4.md')),
    ('Highest-effort flagships: leaderboard', compare_runs(RESULTS, 'v2_high_*')),
    ('Model card (released)', read_text(f'{{DRIVE}}/release_v4/MedScope-4B/README.md')),
""")["source"])),
    ]


def nb25_v4_recipe() -> list[dict]:
    s1, nocf = S1_ARGS, S1_NOCF_ARGS      # inserted as text into the f-strings below: braces stay single
    tgt = ("--views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --negatives {TRAIN_NEG_V4} "
           "--kinds original target_removal natural_negative degraded --epochs 3 --max-steps {S1_STEPS} "
           "--schedule-steps {S1_TOTAL} --mode agentic --window-prob 0.3 --small-zoom --oversample-small 2 "
           "--paraphrase-prob 0.5")
    nocf_abs = nocf + " --min-absent-share {CF_ABSENT}"
    return [
        md(f"""
# MedScope 25: the v4 recipe, like-for-like (ablations, seeds, second base model)

Everything here is stage 1 of the v4 recipe, compared at stage 1: same data pools, same number of optimiser steps,
same learning-rate schedule (checked in the notebook).

| Arm | Training views | Question it answers |
| --- | --- | --- |
| **With CF** (notebook 23 stage 1, seeds 0-2) | originals, lesion erased, edit elsewhere, insertions, degraded, healthy | the recipe |
| **Without CF** (seeds 0-2) | originals, degraded, healthy | do counterfactual views matter? |
| **Without CF, absent-matched** | as above, healthy images repeated to the With-CF share of "absent" answers | is the gain only more "No" answers? |
| **Erasures only** | originals, lesion erased (LaMa and transplant), degraded, healthy: no edits elsewhere, no insertions | do the control edits stop an "edited means absent" shortcut? |
| **MedGemma 1.5 4B**, with and without CF | as With CF / Without CF | does the recipe transfer to a second base model? |

Each model is tested on the main test, the external centres and the fresh external test; the With CF, Without CF,
absent-matched and erasures-only arms (seed 0) also on the erasures remade by three held-out inpainting tools.

**Run it in parallel (recommended):** about 50 A100-hours in total (nine trainings of about 3.5-4 hours, plus
tests). Open this notebook in several Colab sessions at once (one A100 each), set `PARTS` to the number of sessions
and `PART` to 1, 2, ... in each, and choose *Run all* in each. The jobs are split so every session has about the same
amount of work; each writes only its own folders in Drive. With 3 sessions it takes about 19 hours, with 4 about 16,
with 5 about 12 (the first cell after setup prints which jobs each part gets). When all have finished, run the notebook once more with `PART = 'report'` (CPU is fine) for the
summaries and the report. `PART = 'all'` runs everything in one session. Every step resumes.
MedGemma needs `HF_TOKEN` with its terms accepted (https://huggingface.co/{MEDGEMMA}).
""" + SECRETS_NOTE),
        code("""
PARTS = 4     #@param {type:"integer"}
PART = 'all'  #@param ["all", "1", "2", "3", "4", "5", "6", "7", "8", "9", "report"] {allow-input: true}
"""),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
from medscope.eval.runner import load_views
_s1 = json.load(open(f'{ADAPTERS}/v4_s1/state.json'))
S1_STEPS, S1_TOTAL = _s1['opt_step'], _s1['total_steps']    # every other arm takes as many steps on the same LR schedule
pool = [v for f in (TRAIN_V4 + ' ' + TRAIN_NEG_V4).split() for v in load_views(f)]
CF_ABSENT = round(sum(v.kind.value in ('target_removal', 'natural_negative') for v in pool) / len(pool), 3)
print('stage-1 steps:', S1_STEPS, '| schedule length:', S1_TOTAL, "| share of 'absent' answers with CF:", CF_ABSENT)
INP = f'{DRIVE}/inpaint_test'
def test_all(model, adapter, name, heldout=False):
    head, rest = name.split('_', 1)                       # v4q_cf_s0 -> held-out-tool runs v4q_inp_telea_cf_s0_test
    sets = [('test', f'{TEST_VIEWS} {TEST_NEG}', '', f'{name}_test'), ('ext', EXT_VIEWS, '', f'{name}_ext'),
            ('ext2', EXT2, '', f'{name}_ext2')]
    if heldout:
        sets += [('test', f'{INP}/{t}/views.jsonl', f'--vocab-from {TEST_VIEWS} {TEST_NEG}', f'{head}_inp_{t}_{rest}_test')
                 for t in ('telea', 'transplant', 'diffusion')]
    for split, views, extra, run in sets:
        !python scripts/evaluate.py --model {model} --adapter {adapter} --views {views} {extra} --out {RESULTS}/{run} --name {name} --split {split} --batch-size {BATCH}
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
BATCH = 24 if GPU_GB >= 38 else 8      # more test episodes per batch on an A100/H100: same replies, faster
"""),
        md("## Which jobs this session runs"),
        code(f"""
# (model, tag, arm, seed, estimated hours); 'test' = only testing notebook 23's stage 1 (seed 0 with CF)
JOBS = [('{BASE}', 'v4q', 'test', 0, 2.5), ('{BASE}', 'v4q', 'nocf', 0, 6.5), ('{BASE}', 'v4q', 'nocfabs', 0, 6.5),
        ('{BASE}', 'v4q', 'tgt', 0, 6.5), ('{BASE}', 'v4q', 'cf', 1, 5), ('{BASE}', 'v4q', 'nocf', 1, 5),
        ('{BASE}', 'v4q', 'cf', 2, 5), ('{BASE}', 'v4q', 'nocf', 2, 5),
        ('{MEDGEMMA}', 'v4mg', 'cf', 0, 5.5), ('{MEDGEMMA}', 'v4mg', 'nocf', 0, 5.5)]
load = [0.0] * PARTS
owner = {{}}
for i in sorted(range(len(JOBS)), key=lambda i: -JOBS[i][4]):     # longest first, each to the least-loaded part
    k = min(range(PARTS), key=lambda k: load[k])
    owner[i], load[k] = k + 1, load[k] + JOBS[i][4]
for k in range(1, PARTS + 1):
    print(f'part {{k}} (~{{load[k - 1]:.0f}} h):', ', '.join(f'{{j[1]}}_{{j[2]}}_s{{j[3]}}' for i, j in enumerate(JOBS) if owner[i] == k))
# '+' runs parts at the same time on one GPU ('3+4'); ',' runs parts one after the other ('2,9+6': 2 then 9, next to 6)
TOKENS = [[p.strip() for p in t.split(',')] for t in str(PART).split('+')]
MY_PARTS = [p for t in TOKENS for p in t]
MINE = [j for i, j in enumerate(JOBS) if PART == 'all' or str(owner[i]) in MY_PARTS]
GROUPS = [MINE] if PART == 'all' else [[j for i, j in enumerate(JOBS) if str(owner[i]) in t] for t in TOKENS]
print('this session (PART', PART, '):', [f'{{j[1]}}_{{j[2]}}_s{{j[3]}}' for j in MINE] or 'no training or testing')
"""),
        md("## Quick check that MedGemma trains (3 steps on 50 views; only in the session that trains MedGemma)"),
        code(f"""
if any(j[1] == 'v4mg' for j in MINE) and not os.path.exists(f'{{ADAPTERS}}/v4mg_cf_s0/state.json'):
    !python scripts/train_sft.py --model {MEDGEMMA} --views {{TRAIN_V4}} --negatives {{TRAIN_NEG_V4}} --subsample 50 --max-steps 3 --grad-accum 2 --mode agentic --out {{WORK}}/mg_smoke
    print('MedGemma training works')
"""),
        md("## Train and test this session's jobs"),
        code(f"""
ARGS = {{'cf': f'{s1}', 'nocf': f'{nocf}', 'nocfabs': f'{nocf_abs}', 'tgt': f'{tgt}'}}
import threading, subprocess, time
def gpu_monitor(stop):        # GPU use every 5 minutes, printed and saved to Drive (results/gpu_log_part<PART>.txt)
    while not stop.wait(300):
        q = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used,memory.total,power.draw',
                            '--format=csv,noheader'], capture_output=True, text=True).stdout.strip()
        line = time.strftime('%H:%M') + ' GPU util, memory used, memory total, power: ' + q
        print(line, flush=True)
        with open(f"{{RESULTS}}/gpu_log_part{{str(PART).replace('+', '_').replace(',', '_')}}.txt", 'a') as f:
            f.write(line + '\\n')
def run_jobs(jobs):
    for model, tag, arm, seed, _ in jobs:
        if arm == 'test':
            test_all(model, f'{{ADAPTERS}}/v4_s1/final', 'v4q_cf_s0', heldout=True)     # seed 0 with CF = notebook 23's stage 1
            continue
        name = f'{{tag}}_{{arm}}_s{{seed}}'
        out = f'{{ADAPTERS}}/{{name}}'
        if not os.path.exists(f'{{out}}/final/adapter_config.json'):
            a = ARGS[arm]
            !python scripts/train_sft.py --model {{model}} {{a}} --seed {{seed}} --out {{out}}
        done = json.load(open(f'{{out}}/state.json'))['opt_step']
        if abs(done - S1_STEPS) > 0.02 * S1_STEPS:
            raise SystemExit(f'{{name}} took {{done}} steps, stage 1 took {{S1_STEPS}}: not like-for-like, stop and report this')
        test_all(model, f'{{out}}/final', name, heldout=(tag == 'v4q' and seed == 0))
def start_mps():
    # NVIDIA MPS lets the training processes of this tab run their GPU kernels at the same time instead of taking
    # turns; it changes no result. Used only if this runtime has it and a test process works through it.
    if len([g for g in GROUPS if g]) < 2 or not shutil.which('nvidia-cuda-mps-control'):
        return False
    env = {{'CUDA_MPS_PIPE_DIRECTORY': '/tmp/mps_pipe', 'CUDA_MPS_LOG_DIRECTORY': '/tmp/mps_log'}}
    for d in env.values():
        os.makedirs(d, exist_ok=True)
    os.environ.update(env)
    subprocess.run(['nvidia-cuda-mps-control', '-d'], capture_output=True)
    ok = subprocess.run([sys.executable, '-c', 'import torch; x = torch.ones(1024, device="cuda"); print(float(x.sum()))'],
                        capture_output=True, text=True, timeout=300).returncode == 0
    if not ok:
        subprocess.run('echo quit | nvidia-cuda-mps-control', shell=True, capture_output=True)
        for k in env:
            os.environ.pop(k, None)
    return ok
import shutil, sys
n_jobs = max(1, len([g for g in GROUPS if g]))
os.environ['OMP_NUM_THREADS'] = str(max(2, (os.cpu_count() or 8) // n_jobs))   # share the CPU cores between the jobs
print(f'{{n_jobs}} job(s) at once on this GPU | CPU cores: {{os.cpu_count()}} ({{os.environ["OMP_NUM_THREADS"]}} threads per job)')
print('NVIDIA MPS (GPU kernels of the parts run at the same time):', 'on' if start_mps() else 'off')
stop = threading.Event()
threading.Thread(target=gpu_monitor, args=(stop,), daemon=True).start()
errors = []
def guarded(jobs):
    try:
        run_jobs(jobs)
    except BaseException as e:      # noqa: BLE001 - reported after every part has finished
        errors.append(e)
threads = [threading.Thread(target=guarded, args=(g,)) for g in GROUPS if g]
for t in threads:
    t.start()
for t in threads:
    t.join()
stop.set()
if errors:
    raise SystemExit(f'{{len(errors)}} part(s) failed: ' + ' | '.join(str(e)[:300] for e in errors))
"""),
        md("## Summaries and report (PART report, after every part has finished)"),
        gated(("report",), r"""
missing = [f'{j[1]}_{"cf" if j[2] == "test" else j[2]}_s{j[3]}_{s}' for j in JOBS for s in ('test', 'ext', 'ext2')
           if not os.path.exists(f'{RESULTS}/{j[1]}_{"cf" if j[2] == "test" else j[2]}_s{j[3]}_{s}/summary.json')]
print('runs not finished yet:', missing or 'none')
for split in ('test', 'ext', 'ext2'):
    !python scripts/seed_summary.py --results {RESULTS} --arm 'With CF=v4q_cf_s0_{split},v4q_cf_s1_{split},v4q_cf_s2_{split}' --arm 'Without CF=v4q_nocf_s0_{split},v4q_nocf_s1_{split},v4q_nocf_s2_{split}' --out {RESULTS}/v4_seeds_{split}.md
!python scripts/inpainter_summary.py --results {RESULTS} --inpainters telea transplant diffusion --model 'With CF=v4q_cf_s0_test' --model 'Without CF=v4q_nocf_s0_test' --model 'Without CF, absent-matched=v4q_nocfabs_s0_test' --model 'Erasures only=v4q_tgt_s0_test' --ref 'With CF' --training-tools lama transplant --out {RESULTS}/inpainters_v4_ablation.md
"""),
        gated(("report",), "".join(publish("MedScope report - 25 v4 recipe", f"""
    ('Main test: three seeds per arm', read_text(f'{{RESULTS}}/v4_seeds_test.md')),
    ('External centres: three seeds per arm', read_text(f'{{RESULTS}}/v4_seeds_ext.md')),
    ('Fresh external: three seeds per arm', read_text(f'{{RESULTS}}/v4_seeds_ext2.md')),
    ('Main test: With CF vs every ablation arm (seed 0, paired)', significance_table(RESULTS, 'v4q_cf_s0_test', ['v4q_nocf_s0_test', 'v4q_nocfabs_s0_test', 'v4q_tgt_s0_test'])),
    ('External centres: With CF vs every ablation arm (seed 0, paired)', significance_table(RESULTS, 'v4q_cf_s0_ext', ['v4q_nocf_s0_ext', 'v4q_nocfabs_s0_ext', 'v4q_tgt_s0_ext'])),
    ('Fresh external: With CF vs every ablation arm (seed 0, paired)', significance_table(RESULTS, 'v4q_cf_s0_ext2', ['v4q_nocf_s0_ext2', 'v4q_nocfabs_s0_ext2', 'v4q_tgt_s0_ext2'])),
    ('Held-out inpainting tools, ablation arms', read_text(f'{{RESULTS}}/inpainters_v4_ablation.md')),
    ('MedGemma with vs without counterfactual views (main test)', significance_table(RESULTS, 'v4mg_cf_s0_test', ['v4mg_nocf_s0_test', 'v2_base_medgemma15_test'])),
    ('MedGemma with vs without counterfactual views (external centres)', significance_table(RESULTS, 'v4mg_cf_s0_ext', ['v4mg_nocf_s0_ext', 'v2_base_medgemma15_ext'])),
    ('MedGemma with vs without counterfactual views (fresh external)', significance_table(RESULTS, 'v4mg_cf_s0_ext2', ['v4mg_nocf_s0_ext2', 'v2_base_medgemma15_ext2'])),
    ('Qwen vs MedGemma base, same v4 stage-1 recipe', significance_table(RESULTS, 'v4q_cf_s0_test', ['v4mg_cf_s0_test'])),
    ('Stage 1 vs the final model (what stages 2-3 add)', significance_table(RESULTS, 'v4_final_test', ['v4q_cf_s0_test'])),
""")["source"])),
    ]


def nb24c_frontier() -> list[dict]:
    """Notebook 24, section 4 only (frontier API runs), as its own notebook for a CPU session."""
    c = nb24_v4_eval()
    pick = lambda i: c[i]
    assert "PART = 'all'" in "".join(c[1]["source"]) and "if PART in ('all', 'C')" in "".join(c[16]["source"])
    return [md("""
# MedScope 24c: frontier flagships only (API, CPU runtime)

Section 4 of notebook 24 on its own: gpt-6-astra, claude-opus-5-5 and gemini-4-argon on the fresh internal and fresh
external tests, the held-out question wordings (150 cases), their highest reasoning setting (150 cases) and standard
VQA. Runs on a **CPU** runtime; every run resumes and finished runs are skipped. Colab secrets `OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`. When it has finished, run notebook 24 with `PART = 'report'`.
"""), code("PART = 'C'"), pick(2), pick(4), pick(5), pick(6), pick(7), pick(8), pick(15), pick(16)]


def nb25_part(parts: str, jobs: str):
    """Notebook 25 fixed to one set of parts (PARTS = 9), so each tab needs no settings."""
    def build() -> list[dict]:
        cells = nb25_v4_recipe()
        i = next(k for k, c in enumerate(cells) if "PARTS = " in "".join(c["source"]) and "#@param" in "".join(c["source"]))
        cells[i] = code(f"PARTS = 9\nPART = {parts!r}      # this notebook's jobs: {jobs}")
        cells.insert(0, md(f"""
# MedScope 25 (part {parts.replace(',', ', then ').replace('+', ' and ')}): {jobs}

Part of notebook 25 fixed to these jobs: open it in its own tab on an **A100 or G4** runtime and choose **Run all**.
Nothing to set. The jobs run at the same time on the one GPU (a Qwen job needs about 16 GB, so two fit on a 40 GB
A100). Finished work is skipped and interrupted training resumes from its last checkpoint. With two 40 GB GPUs: 25e and
25f, then 25g and 25h for what is left.
"""))
        return cells
    return build


def nb24r_report() -> list[dict]:
    """Notebook 24 fixed to PART = 'report' (CPU): analyses, the final report and the release."""
    cells = nb24_v4_eval()
    assert "PART = 'all'" in "".join(cells[1]["source"])
    cells[1] = code("PART = 'report'")
    cells[0] = md("""
# MedScope 24r: final report of notebook 24 (CPU)

Run after notebooks 24 and 24c have finished. **CPU runtime, Run all, nothing to set.** Builds every paired
comparison, the breakdowns, the label check and the figures from the stored results, publishes the report, and
uploads the v4 model and the benchmark to private Hugging Face repositories (Colab secret `HF_TOKEN` with write
access and Notebook access switched on). About 45 minutes.
""")
    return cells


def nb26_siim_fullres() -> list[dict]:
    full_runs = ["v4_final_siimfull", "v4q_cf_s0_siimfull", "v4q_nocf_s0_siimfull", "v2_base_qwen35_siimfull",
                 "v2_gemini_siimfull"]
    low_runs = ["v4_final_ext2", "v4q_cf_s0_ext2", "v4q_nocf_s0_ext2", "v2_base_qwen35_ext2", "v2_gemini_ext2"]
    return [
        md("""
# MedScope 26: SIIM pneumothorax at original resolution (post-hoc analysis)

**Not part of the pre-registered evaluation; no model is changed.** On the fresh external test every Qwen-based model
(the base model, both stage-1 arms and MedScope v4) missed nearly all SIIM pneumothoraxes. That test used a 256-pixel
copy of SIIM. This notebook rebuilds exactly the same images from the original SIIM-ACR files (1024 pixels, saved at
768 like every other image in this project), builds the same views, and tests the same models, to see whether
resolution is the cause.

**Needs:** an A100 or L4 runtime, about 1 hour; the Colab secrets `KAGGLE_USERNAME` and `KAGGLE_KEY` (kaggle.com ->
your profile -> Settings -> API -> *Create New Token*; the downloaded kaggle.json holds both values) with Notebook
access switched on, plus `HF_TOKEN` (and `GEMINI_API_KEY` for the optional gemini-4-argon run, about $2). Downloads
the SIIM-ACR training DICOMs (Kaggle dataset seesee/siim-train-test, about 2 GB).
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code("!pip install -q kaggle pydicom"), code(LAMA_CELL), code(RESTORE_ALL),
        code(RESTORE_V4),
        md("## 1. Original SIIM-ACR images"),
        code(r"""
import glob
for k in ('KAGGLE_USERNAME', 'KAGGLE_KEY', 'GEMINI_API_KEY'):
    if secret(k):
        os.environ[k] = secret(k)
import subprocess
SIIM = f'{WORK}/raw/siim_full'
SOURCES = ['jesperdramsch/siim-acr-pneumothorax-segmentation-data', 'seesee/siim-train-test']   # SIIM-ACR DICOMs + RLE masks
MANUAL = f'{DRIVE}/siim'      # or put the Kaggle download here yourself: archive.zip, or the unzipped folder
dcm = lambda: glob.glob(f'{SIIM}/**/*.dcm', recursive=True)
if not dcm() and os.path.isdir(MANUAL):
    for z in glob.glob(f'{MANUAL}/*.zip'):
        local = f'{WORK}/raw/{os.path.basename(z)}'       # copy off Drive first: unzip on a Drive file can fail mid-read
        if not os.path.exists(local) or os.path.getsize(local) != os.path.getsize(z):
            print('copying', z, f'({os.path.getsize(z) / 2 ** 30:.1f} GB)')
            os.makedirs(os.path.dirname(local), exist_ok=True)
            subprocess.run(['cp', z, local], check=True)
        print('unzipping', local)
        r = subprocess.run(['unzip', '-q', '-o', local, '-d', SIIM], capture_output=True, text=True)
        if r.returncode not in (0, 1) and not dcm():    # 1 = warnings only; 2 with files extracted = minor zip damage
            raise SystemExit(f'unzip failed ({r.returncode}): {(r.stderr or r.stdout)[-500:]}\n'
                             'The zip on Drive may be incomplete: check its size, or download it again.')
        if r.returncode:
            print(f'unzip finished with code {r.returncode} (continuing: {len(dcm())} DICOM files extracted)')
    if not dcm() and glob.glob(f'{MANUAL}/**/*.dcm', recursive=True):
        SIIM = MANUAL
if not dcm():
    if not os.environ.get('KAGGLE_KEY'):
        raise SystemExit(f'Put the SIIM-ACR download (archive.zip) in {MANUAL}, or add the Colab secrets KAGGLE_USERNAME '
                         'and KAGGLE_KEY with Notebook access switched on, then rerun this cell.')
    os.makedirs(SIIM, exist_ok=True)
    for ds in SOURCES:
        r = subprocess.run(['kaggle', 'datasets', 'download', '-d', ds, '-p', SIIM, '--unzip'], capture_output=True, text=True)
        if dcm():
            print('downloaded', ds)
            break
        print(ds, 'not available:', (r.stderr or r.stdout).strip()[-300:])
if not dcm():
    raise SystemExit(f'No SIIM-ACR DICOMs (see above). Download "SIIM ACR Pneumothorax Segmentation Data" from '
                     'https://www.kaggle.com/datasets/jesperdramsch/siim-acr-pneumothorax-segmentation-data (Download '
                     f'button -> archive.zip), put archive.zip in {MANUAL} on Drive, and rerun this cell.')
print(len(dcm()), 'DICOM files;', glob.glob(f'{SIIM}/**/*.csv', recursive=True))
"""),
        md("## 2. The same SIIM cases at original resolution, and their views"),
        code(r"""
FULL = f'{V4}/siim_full'
!python scripts/siim_fullres.py --views {EXT2} --siim {SIIM} --out {FULL}
!python scripts/build_views.py --manifest {FULL}/cases_test.jsonl --out {FULL}/views --inpainter lama
!python scripts/check_views.py --views {FULL}/views/views.jsonl
SIIMFULL = f'{FULL}/views/views_clean.jsonl {FULL}/negatives/views_negatives_external.jsonl'
"""),
        md("## 3. The same models (GPU), and gemini-4-argon (API, optional)"),
        code(f"""
import torch
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 >= 38 else 8
FINAL = json.load(open(f'{{ADAPTERS}}/final_choice_v4.json'))['adapter']
MODELS = [('v4_final', FINAL), ('v4q_cf_s0', f'{{ADAPTERS}}/v4_s1/final'), ('v4q_nocf_s0', f'{{ADAPTERS}}/v4q_nocf_s0/final'),
          ('v2_base_qwen35', None)]
for run, adapter in MODELS:
    a = f'--adapter {{adapter}}' if adapter else ''
    !python scripts/evaluate.py --model {BASE} {{a}} --views {{SIIMFULL}} --out {{RESULTS}}/{{run}}_siimfull --name {{run}}-siimfull --split siimfull --batch-size {{BATCH}}
if os.environ.get('GEMINI_API_KEY'):
    !python scripts/evaluate.py --api gemini --model gemini-4-argon --views {{SIIMFULL}} --out {{RESULTS}}/v2_gemini_siimfull --name gemini-4-argon-siimfull --split siimfull --batch-size 8
"""),
        md("## 4. 256 pixels vs original resolution"),
        code(f"""
from medscope.eval.runner import scored_rows
# the same cases in both columns: only the SIIM cases found in the original-resolution data
MATCHED = {{json.loads(l)['case_id'].replace('siimfull', 'siimext', 1) for l in open(f'{{FULL}}/cases_test.jsonl') if l.strip()}}
def present(run, prefix):
    if not os.path.exists(f'{{RESULTS}}/{{run}}'):
        return 0, 0
    rows = [r for r in scored_rows(f'{{RESULTS}}/{{run}}') if r['case_id'].startswith(prefix) and r['kind'] == 'original'
            and r['case_id'].replace('siimfull', 'siimext', 1) in MATCHED]
    return sum(r['action'] == 'answer' and not r.get('claims_absent') for r in rows), len(rows)
lines = [f'Same {{len(MATCHED)}} pneumothorax cases in both columns.', '',
         '| Model | Pneumothorax called present, 256 px | at original resolution |', '| --- | --- | --- |']
for low, full in zip({low_runs!r}, {full_runs!r}):
    (a, n), (b, m) = present(low, 'siimext'), present(full, 'siimfull')
    lines.append(f'| {{full.replace("_siimfull", "")}} | {{a}}/{{n}} ({{a / max(n, 1):.0%}}) | {{b}}/{{m}} ({{b / max(m, 1):.0%}}) |')
SIIM_TABLE = '\\n'.join(lines)
open(f'{{RESULTS}}/siim_fullres.md', 'w').write(SIIM_TABLE + '\\n')
print(SIIM_TABLE)
"""),
        publish("MedScope report - 26 SIIM full resolution", f"""
    ('Matched cases', read_text(f'{{FULL}}/report.txt')),
    ('Pneumothorax called present: 256 px vs original resolution', read_text(f'{{RESULTS}}/siim_fullres.md')),
    ('All metrics by source (SIIM rows: siimext = 256 px, siimfull = original resolution)', by_dataset(RESULTS, {low_runs + full_runs!r})),
"""),
    ]


PTX_PROBE_CELL = r"""
# GPU (about 15 min on an L4): stage 2 on the original-resolution SIIM cases, and every model asked a second question on
# the same pneumothorax images ("Is there an abnormality in this chest X-ray?"): is the miss about the image or the word?
!cd /content/medscope && git fetch -q && git reset -q --hard origin/main
import json, torch
from dataclasses import replace
from medscope.eval.runner import load_views
FULL = f'{V4}/siim_full'
SIIMFULL = f'{FULL}/views/views_clean.jsonl {FULL}/negatives/views_negatives_external.jsonl'
PROBE = f'{FULL}/probe_abnormality.jsonl'
with open(PROBE, 'w') as f:
    for v in load_views(f'{FULL}/views/views_clean.jsonl'):
        if v.kind.value == 'original':
            f.write(json.dumps(replace(v, view_id=v.view_id.replace('__original', 'abn__original'),
                                       question='Is there an abnormality in this chest X-ray?').to_dict()) + '\n')
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 >= 38 else 8
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
STAGES = [('v4q_cf_s0', f'{ADAPTERS}/v4_s1/final'), ('v4_s2', f'{ADAPTERS}/v4_s2/final'), ('v4_final', FINAL),
          ('v2_base_qwen35', None)]
!python scripts/evaluate.py --model Qwen/Qwen3.5-4B --adapter {ADAPTERS}/v4_s2/final --views {SIIMFULL} --out {RESULTS}/v4_s2_siimfull --name v4-stage2-siimfull --split siimfull --batch-size {BATCH}
for run, adapter in STAGES:
    a = f'--adapter {adapter}' if adapter else ''
    !python scripts/evaluate.py --model Qwen/Qwen3.5-4B {a} --views {PROBE} --out {RESULTS}/{run}_siimabn --name {run}-siimabn --split siimabn --batch-size {BATCH}
"""

PTX_DIAG_CELL = r"""
# CPU (a few minutes): what each stage was trained on, in-domain detection by stage, lesion size; report to Drive
import subprocess, sys
S1 = f"--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --mode agentic --subsample 16000 --window-prob 0.3 --small-zoom --oversample-small 2 --paraphrase-prob 0.5"
S2 = (f"--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --subsample 3000 --replays {ADAPTERS}/v4_rft/samples.jsonl --hard-repeat 3 "
      "--mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
S3 = (f"--views {TRAIN_V4} {DRIVE}/external/vqa_train/views_vqa_train.jsonl --negatives {TRAIN_NEG_V4} --subsample 5000 "
      "--mode agentic --min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
R = RESULTS
runs = [('Stage 1, validation', 'v4_s1_val'), ('Stage 2, validation', 'v4_s2_val'), ('Stage 3, validation', 'v4_s3_val'),
        ('Stage 1, main test', 'v4q_cf_s0_test'), ('Final, main test', 'v4_final_test'), ('Final, fresh internal', 'v4_final_fresh')]
probes = [('Base Qwen', 'v2_base_qwen35_siimfull'), ('Stage 1', 'v4q_cf_s0_siimfull'), ('Stage 2', 'v4_s2_siimfull'),
          ('Final', 'v4_final_siimfull'), ('Base Qwen, abnormality question', 'v2_base_qwen35_siimabn'),
          ('Stage 1, abnormality question', 'v4q_cf_s0_siimabn'), ('Stage 2, abnormality question', 'v4_s2_siimabn'),
          ('Final, abnormality question', 'v4_final_siimabn')]
cmd = [sys.executable, 'scripts/diagnose_finding.py', '--finding', 'pneumothorax',
       '--stage', 'Stage 1', S1, '--stage', 'Stage 2', S2, '--stage', 'Stage 3 (final)', S3,
       '--views', *f'{VAL_V4} {VAL_NEG_V4} {TEST_VIEWS} {TEST_NEG} {FRESH}'.split(),
       *[a for n, r in runs if os.path.exists(f'{R}/{r}') for a in ('--run', f'{n}={R}/{r}')],
       '--probe-views', *SIIMFULL.split(), PROBE,
       *[a for n, r in probes if os.path.exists(f'{R}/{r}') for a in ('--probe-run', f'{n}={R}/{r}')],
       '--out', f'{R}/26b_pneumothorax_diagnosis.md']
subprocess.run(cmd, check=True, cwd='/content/medscope')
"""


def nb26b_diagnosis() -> list[dict]:
    """Why the final model misses pneumothorax (post hoc, nothing trained): run after notebook 26."""
    return [
        md("""
# MedScope 26b: why is pneumothorax missed? (post-hoc diagnosis)

Run after notebook 26, on an A100 or L4 (about 20 minutes). Trains nothing and changes no result. Writes
`results/26b_pneumothorax_diagnosis.md`:
1. what each training stage was trained to answer to questions naming pneumothorax (each stage's exact training list);
2. pneumothorax detection by stage on validation, the main test and the fresh internal test;
3. lesion size in training vs the SIIM cases, and detection by size;
4. the same SIIM images asked "Is there an abnormality?" instead: a miss of the image or of the word.
"""),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code("assert os.path.exists(f'{V4}/siim_full/views/views_clean.jsonl') or os.path.exists(f'{RESULTS}/v4_final_siimfull/summary.json'), 'run notebook 26 first'"),
        code(PTX_PROBE_CELL), code(PTX_DIAG_CELL),
    ]


def nb27_v41() -> list[dict]:
    """Post-hoc remedy for the missed pneumothorax: v4.1 = stage 3 redone with SIIM pneumothorax training cases."""
    c26 = nb26_siim_fullres()
    siim_data = next(c for c in c26 if "MANUAL =" in "".join(c["source"]))
    siim_full = next(c for c in c26 if "siim_fullres.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    tests = ["test", "ext", "fresh", "ext2", "siimfull", "siimte"]
    return [
        md("""
# MedScope 27: v4.1, a post-hoc fix for the missed pneumothorax

**Post hoc, separate from the pre-registered evaluation; v4 stays the main model.** Notebook 26b showed that v4 misses
pneumothorax because training held almost no pneumothorax images (4, all large) and validation none, and that the
last stage (stage 3) turned the earlier stages' partial detection into none. v4.1 redoes only stage 3, from the same
stage 2, with the same data, settings and seed, plus SIIM-ACR pneumothorax images (and as many lesion-free ones) from
patients that appear nowhere in the evaluation. It is then tested on new SIIM patients and on every earlier test, to
check that nothing else got worse.

Also here: the control for the open question of notebook 26b (does v4 call every chest X-ray abnormal?).

**Needs:** an A100 (about 4-5 hours, every step resumes), `HF_TOKEN`, the SIIM-ACR `archive.zip` in
`MyDrive/medscope/siim/` (as for notebook 26). Optional `GEMINI_API_KEY` adds gemini-4-argon on the new SIIM test (about $2).
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code("!pip install -q kaggle pydicom"), code(LAMA_CELL), code(RESTORE_ALL),
        code(RESTORE_V4), code(RESTORE_EVAL),
        md("## 1. SIIM-ACR images, and the SIIM cases of notebook 26"),
        siim_data,
        code("FULL = f'{V4}/siim_full'\nif not os.path.exists(f'{FULL}/views/views_clean.jsonl'):\n" +
             "".join("    " + l for l in "".join(siim_full["source"]).splitlines(keepends=True)) +
             "\nSIIMFULL = f'{FULL}/views/views_clean.jsonl {FULL}/negatives/views_negatives_external.jsonl'"),
        md("""## 2. The open question of notebook 26b (GPU, about 5 minutes)

Asked "Is there an abnormality?", v4 said yes on 35 of the 42 pneumothorax images. Here the same question on the 48
SIIM images without pneumothorax: if v4 says yes about as often there, the "yes" carries no information."""),
        code(r"""
import json, torch
from dataclasses import replace
from medscope.eval.runner import load_views, scored_rows
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 >= 38 else 8
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
CTRL = f'{FULL}/probe_abnormality_healthy.jsonl'
with open(CTRL, 'w') as f:
    for v in load_views(f'{FULL}/negatives/views_negatives_external.jsonl'):
        f.write(json.dumps(replace(v, view_id=v.view_id.replace('__natural_negative', 'abn__natural_negative'),
                                   question='Is there an abnormality in this chest X-ray?').to_dict()) + '\n')
for run, adapter in [('v4_final', FINAL), ('v4q_cf_s0', f'{ADAPTERS}/v4_s1/final'), ('v2_base_qwen35', None)]:
    a = f'--adapter {adapter}' if adapter else ''
    !python scripts/evaluate.py --model Qwen/Qwen3.5-4B {a} --views {CTRL} --out {RESULTS}/{run}_siimabnneg --name {run}-siimabnneg --split siimabnneg --batch-size {BATCH}
said_yes = lambda run, kind: [r['action'] == 'answer' and not r.get('claims_absent') for r in scored_rows(f'{RESULTS}/{run}') if r['kind'] == kind] if os.path.exists(f'{RESULTS}/{run}') else []
lines = ['| Model | "Abnormal": pneumothorax images | "Abnormal": images without pneumothorax |', '| --- | --- | --- |']
for run in ('v4_final', 'v4q_cf_s0', 'v2_base_qwen35'):
    p, n = said_yes(f'{run}_siimabn', 'original'), said_yes(f'{run}_siimabnneg', 'natural_negative')
    lines.append(f'| {run} | {sum(p)}/{len(p)} | {sum(n)}/{len(n)} |')
CTRL_TABLE = '\n'.join(lines)
open(f'{RESULTS}/siim_abnormality_control.md', 'w').write(CTRL_TABLE + '\n')
print(CTRL_TABLE)
"""),
        md("## 3. SIIM training, validation and new test patients (none in any earlier evaluation)"),
        code(r"""
ST = f'{V4}/siim_train'
if not os.path.exists(f'{ST}/test/cases.jsonl'):
    !python scripts/prepare_siim_train.py --siim {SIIM} --exclude-views {EXT2} {SIIMFULL} --out {ST} --train 150 --val 50 --test 100
for split in ('train', 'val', 'test'):
    extra = '--v4-degradations' if split == 'train' else ''
    if not os.path.exists(f'{ST}/{split}/views/views_clean.jsonl'):
        !python scripts/build_views.py --manifest {ST}/{split}/cases.jsonl --out {ST}/{split}/views --inpainter lama {extra}
        !python scripts/check_views.py --views {ST}/{split}/views/views.jsonl
SIIM_TRAIN = f'{ST}/train/views/views_clean.jsonl {ST}/train/negatives.jsonl'
SIIM_VAL = f'{ST}/val/views/views_clean.jsonl {ST}/val/negatives.jsonl'
SIIM_TEST = f'{ST}/test/views/views_clean.jsonl {ST}/test/negatives.jsonl'
!cat {ST}/report.txt
"""),
        md("## 4. v4.1: stage 3 again, from the same stage 2, plus the SIIM training cases (GPU, about 1.5 hours)"),
        code(f"""
REPLAY = f'{{DRIVE}}/external/vqa_train/views_vqa_train.jsonl'
if not os.path.exists(f'{{ADAPTERS}}/v41_s3/final/adapter_config.json'):
    !python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/v4_s2/final {s3} --extra-views {{SIIM_TRAIN}} --out {{ADAPTERS}}/v41_s3
V41 = f'{{ADAPTERS}}/v41_s3/final'
"""),
        md("""## 5. Validation and the rule fixed before any v4.1 test result

v4.1 passes if, on the v4 validation set, its net utility is at least v4's minus 0.02 and its rate of claimed findings
on healthy images at most v4's plus 0.02 (the pre-registered stage rule), and it detects more pneumothoraxes than v4
on the SIIM validation patients. It is tested either way; the paper reports whether it passed."""),
        code(f"""
!python scripts/evaluate.py --model {BASE} --adapter {{V41}} --views {{VAL_V4}} {{VAL_NEG_V4}} --out {{RESULTS}}/v41_val --name medscope-v4.1 --split validation --batch-size {{BATCH}}
for run, adapter in [('v41', V41), ('v4_final', FINAL)]:
    !python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{SIIM_VAL}} --out {{RESULTS}}/{{run}}_siimval --name {{run}}-siimval --split siimval --batch-size {{BATCH}}
m = lambda run, k: json.load(open(f'{{RESULTS}}/{{run}}/summary.json'))['metrics'][k]['value']
det = lambda run: (lambda p: sum(p) / max(1, len(p)))(said_yes(run, 'original'))
U41, U4, H41, H4 = m('v41_val', 'net_utility'), m('v4_s3_val', 'net_utility'), m('v41_val', 'natural_hallucination_rate'), m('v4_s3_val', 'natural_hallucination_rate')
passed = U41 >= U4 - 0.02 and H41 <= H4 + 0.02 and det('v41_siimval') > det('v4_final_siimval')
RULE = (f'validation net utility {{U41:.3f}} (v4 {{U4:.3f}}), healthy-image claims {{H41:.1%}} (v4 {{H4:.1%}}), '
        f'SIIM validation pneumothorax detected {{det("v41_siimval"):.0%}} (v4 {{det("v4_final_siimval"):.0%}}): '
        + ('PASSED' if passed else 'NOT PASSED'))
json.dump({{'adapter': V41, 'passed': passed, 'rule': RULE}}, open(f'{{ADAPTERS}}/v41_choice.json', 'w'), indent=1)
print(RULE)
"""),
        md("## 6. Every test (GPU, about 1.5 hours) and gemini-4-argon on the new SIIM patients (optional)"),
        code(f"""
SETS = {{'test': f'{{TEST_VIEWS}} {{TEST_NEG}}', 'ext': EXT_VIEWS, 'fresh': FRESH, 'ext2': EXT2, 'siimfull': SIIMFULL, 'siimte': SIIM_TEST}}
for split in {tests!r}:
    !python scripts/evaluate.py --model {BASE} --adapter {{V41}} --views {{SETS[split]}} --out {{RESULTS}}/v41_{{split}} --name medscope-v4.1 --split {{split}} --batch-size {{BATCH}}
!python scripts/evaluate.py --model {BASE} --adapter {{FINAL}} --views {{SIIM_TEST}} --out {{RESULTS}}/v4_final_siimte --name medscope-v4 --split siimte --batch-size {{BATCH}}
!python scripts/evaluate.py --model {BASE} --views {{SIIM_TEST}} --out {{RESULTS}}/v2_base_qwen35_siimte --name qwen3.5-4b --split siimte --batch-size {{BATCH}}
if secret('GEMINI_API_KEY'):
    os.environ['GEMINI_API_KEY'] = secret('GEMINI_API_KEY')
    !python scripts/evaluate.py --api gemini --model gemini-4-argon --views {{SIIM_TEST}} --out {{RESULTS}}/v2_gemini_siimte --name gemini-4-argon --split siimte --batch-size 8
!python scripts/evaluate.py --model {BASE} --adapter {{V41}} --views {{VQA_VIEWS}} --out {{RESULTS}}/v41_vqa --name medscope-v4.1 --split vqa --batch-size {{BATCH}}
lines = ['| Model | New SIIM patients: pneumothorax found | New SIIM patients: healthy called positive | Notebook 26 SIIM cases: found |',
         '| --- | --- | --- | --- |']
rate = lambda run, kind: (lambda p: f'{{sum(p)}}/{{len(p)}} ({{sum(p) / max(1, len(p)):.0%}})')(said_yes(run, kind))
for tag in ('v41', 'v4_final', 'v2_base_qwen35', 'v2_gemini'):
    lines.append(f'| {{tag}} | {{rate(tag + "_siimte", "original")}} | {{rate(tag + "_siimte", "natural_negative")}} | {{rate(tag + "_siimfull", "original")}} |')
PTX_TABLE = '\\n'.join(lines)
open(f'{{RESULTS}}/v41_pneumothorax.md', 'w').write(PTX_TABLE + '\\n')
print(PTX_TABLE)
"""),
        publish("MedScope report - 27 v4.1 pneumothorax fix", f"""
    ('Post hoc: what v4.1 is', 'Stage 3 of v4 redone from the same stage 2 with the same data, settings and seed, plus 150 SIIM pneumothorax images and 150 lesion-free SIIM images from patients in no earlier evaluation. v4 remains the pre-registered model.'),
    ('SIIM patients', read_text(f'{{ST}}/report.txt')),
    ('Does v4 call every chest X-ray abnormal? (open question of notebook 26b)', read_text(f'{{RESULTS}}/siim_abnormality_control.md')),
    ('Rule fixed before any v4.1 test result', RULE),
    ('Pneumothorax: new SIIM patients and the notebook 26 cases', read_text(f'{{RESULTS}}/v41_pneumothorax.md')),
    ('Main test: v4.1 vs v4 (paired)', significance_table(RESULTS, 'v41_test', ['v4_final_test'])),
    ('External centres: v4.1 vs v4 (paired)', significance_table(RESULTS, 'v41_ext', ['v4_final_ext'])),
    ('Fresh internal: v4.1 vs v4 (paired)', significance_table(RESULTS, 'v41_fresh', ['v4_final_fresh'])),
    ('Fresh external: v4.1 vs v4 (paired; its SIIM part shares the source with v4.1 training, not the patients)', significance_table(RESULTS, 'v41_ext2', ['v4_final_ext2'])),
    ('New SIIM patients: v4.1 vs v4 (paired)', significance_table(RESULTS, 'v41_siimte', ['v4_final_siimte', 'v2_base_qwen35_siimte'])),
    ('All metrics by source', by_dataset(RESULTS, ['v41_test', 'v4_final_test', 'v41_ext2', 'v4_final_ext2', 'v41_siimte', 'v4_final_siimte'])),
    ('Standard VQA: v4.1 vs v4', vqa_table(RESULTS, ['v41_vqa', 'v4_final_vqa'])),
"""),
    ]


def nb28_reader_study() -> list[dict]:
    """Reader study: build the blinded page from the main test set, publish it, and later score the answers."""
    return [
        md("""
# MedScope 28: reader study (physicians)

Two questions per image, answered by physician readers on a web page: has the image been digitally edited, and is the
finding there? The live page (pack 2, 128 images: 32 each of unmodified lesion images, lesion-erased images (the LaMa erasures the
models were tested on), control-edited images (the same shape erased elsewhere with the same tool, lesion intact) and
unmodified lesion-free images, from different cases) **stays exactly as the readers received it**; rerunning section 1
does not touch it. Lesion-free images mean "no lesion" is not a cue for "edited"; control-edited images let readers
rate the control edit as well as the erasure.

**Supplement (pack 3).** With 32 erased images even zero residual findings cannot clear a 10% exact upper bound
(10.9%); the review asked for at least 36 independent erasures. Section 1 therefore adds a supplement of 24 images
per kind (96 images, about 1 hour) from cases not in pack 2, published at `.../medscope-reader/pack3/`, for the same
readers to do after the first page. Localized findings (polyps, nodules, masses, tumours) are drawn first; diffuse
findings and pneumothorax are included as named stress tests and reported apart. Scoring pools both packs
(56 erased images), matching each answer file to its pack by id. The keys stay in Drive; the pages hold no key.

**Reader design (fixed before any answer is seen):** two readers qualified for each modality (thoracic imaging,
breast ultrasound, neuroradiology, GI endoscopy) and a third adjudicator for disagreements; the supplement page
records specialty and years of experience; arm identity is masked (same PNG format, no metadata, shuffled per
reader); agreement is reported on clinical presence and on edit detectability. The criterion (residual finding on at
most 10% of erased images, exact upper bound) is judged per image by reader majority on the localized findings.

**Reader design (fixed before any answer is seen):** two readers qualified for each modality (thoracic imaging,
breast ultrasound, neuroradiology, GI endoscopy) and a third adjudicator for disagreements; readers record specialty
and years of experience on the page; arm identity is masked (same PNG format, no metadata, shuffled per reader);
agreement is reported on clinical presence and on edit detectability. The criterion (residual finding on at most 10%
of erased images, exact upper bound) is judged per image by reader majority on the localized findings.

**Before you start (once):**
1. On GitHub create an empty **public** repository named `medscope-reader` (no README).
2. Your Colab secret `GITHUB_TOKEN` needs write access to it (fine-grained token: *Contents: Read and write* on
   `medscope-reader`), with Notebook access switched on.
3. After section 1 has run: in `medscope-reader` -> Settings -> Pages, choose *Deploy from a branch*, branch `main`,
   folder `/ (root)`, Save. The page appears at `https://bhaskargurram-ai.github.io/medscope-reader/` within a minute.

**Runtime:** CPU is fine. Section 1 takes about 5 minutes and republishes the page (readers who had started the
first pack start again; their saved progress is kept apart). Run section 2 after the readers have sent their answer
files: put them (`reader_XX.json`) in `MyDrive/medscope/reader/answers/`.
"""),
        code(SETUP), code(RESTORE_ALL),
        md("## 1. Build the page and publish it"),
        code(r"""
RS = f'{DRIVE}/reader'
os.makedirs(f'{RS}/answers', exist_ok=True)
KEY2, KEY3 = f'{RS}/key_v2.json', f'{RS}/key_v3.json'
assert os.path.exists(KEY2) and os.path.exists(f'{RS}/site_v2.tar'), 'pack 2 (the live page) must exist in Drive'
PACK = f'{WORK}/reader_site'                       # the published tree: pack 2 at the root, the supplement under pack3/
os.makedirs(f'{PACK}/site/pack3', exist_ok=True)
!tar -C {PACK}/site -xf {RS}/site_v2.tar           # the live page, byte for byte
SUPP = f'{WORK}/reader_pack3'
if not os.path.exists(KEY3):
    !python scripts/make_reader_study.py --views {TEST_VIEWS} --negatives {TEST_NEG} --out {SUPP} --per-kind 24 --seed 3 --exclude-keys {KEY2}
    !cp {SUPP}/key.json {KEY3}
    !cd {SUPP}/site && tar -cf {RS}/site_v3.tar .
!tar -C {PACK}/site/pack3 -xf {RS}/site_v3.tar
KEY = f'{KEY2} {KEY3}'                             # scoring pools both packs
# the page code (not the images or items): the current reader/index.html, so fixes reach both packs
!cp reader/index.html {PACK}/site/index.html
!cp reader/index.html {PACK}/site/pack3/index.html
tok = (secret('GITHUB_TOKEN') or '').strip()
if not tok:
    raise SystemExit('Add the Colab secret GITHUB_TOKEN (write access to medscope-reader), then rerun this cell.')
remote = f'https://x-access-token:{tok}@github.com/bhaskargurram-ai/medscope-reader.git'
who = git('log', '-1', '--format=%an|%ae', cwd='/content/medscope').stdout.strip().split('|')   # the repository's own author
r = subprocess.run(f'cd {PACK}/site && rm -rf .git && git init -q -b main && git add -A && '
                   f'git -c user.name="{who[0]}" -c user.email="{who[1]}" commit -q -m "Reader study" && '
                   f'git push -q --force {remote} main', shell=True, capture_output=True, text=True)
print(r.stderr.replace(tok, '***') or 'published')
if r.returncode:
    raise SystemExit('Push failed: check that medscope-reader exists and the token can write to it.')
print('Live page unchanged: https://bhaskargurram-ai.github.io/medscope-reader/')
print('Supplement for the same readers: https://bhaskargurram-ai.github.io/medscope-reader/pack3/')
"""),
        md("## 2. Score the answers (after the readers have sent their files)"),
        code(r"""
import glob
answers = sorted(glob.glob(f'{RS}/answers/*.json'))
print(len(answers), 'answer file(s):', [os.path.basename(a) for a in answers])
if answers:
    !python scripts/make_reader_study.py --score --key {KEY} --answers {' '.join(answers)} --out {RESULTS}/reader_study.md
"""),
        md("## 3. What adjudication changes: labels confirmed / disputed / indeterminate, comparisons on reader-confirmed cases, sensitivity by finding"),
        code(f"""
if answers:
    frontier = {[r for r, _, _ in FRONTIER]!r}
    labels = ' '.join(f"'{{r}}={{n}}'" for r, n in {[(r, m) for r, _, m in FRONTIER]!r})
    !python scripts/adjudicate.py --key {{KEY}} --answers {{' '.join(answers)}} --results {{RESULTS}} --views {{TEST_VIEWS}} {{TEST_NEG}} --ref v4_final_test --runs {{' '.join(frontier)}} --labels {{labels}} 'v4_final_test=MedScope-4B' --out {{RESULTS}}/reader_adjudication.md
    print(open(f'{{RESULTS}}/reader_adjudication.md').read()[:4000])
"""),
    ]


def nb29_review() -> list[dict]:
    """Three checks asked for by the independent review: a factorial ablation that separates the control edit from
    lesion insertion, a linear probe on the frozen vision encoder, and patient-level bootstrap intervals."""
    c = nb25_v4_recipe()
    ctrl = ("--views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --negatives {TRAIN_NEG_V4} "
            "--kinds original target_removal random_removal natural_negative degraded --epochs 3 --max-steps {S1_STEPS} "
            "--schedule-steps {S1_TOTAL} --mode agentic --window-prob 0.3 --small-zoom --oversample-small 2 --paraphrase-prob 0.5")
    ins = ("--views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl {V4}/inserted/views.jsonl --negatives {TRAIN_NEG_V4} "
           "--kinds original target_removal natural_negative degraded --epochs 3 --max-steps {S1_STEPS} "
           "--schedule-steps {S1_TOTAL} --mode agentic --window-prob 0.3 --small-zoom --oversample-small 2 --paraphrase-prob 0.5")
    frontier = [r for r, _, _ in FRONTIER]
    return [
        md("""
# MedScope 29: review checks (factorial ablation, encoder probe, patient-level bootstrap)

Three analyses the independent review of the manuscript asked for. Nothing here changes the selected model or any
confirmatory number; every result goes into the paper's robustness and limitations sections.

| Part | What | Why | GPU time |
| --- | --- | --- | --- |
| 1 | Two more stage-1 arms, like-for-like with notebook 25: **control edits without insertions** and **insertions without control edits** | notebook 25's erasures-only arm removed both at once; this separates them (2 x 2 with the recipe and erasures-only arms) | about 6.5 h each, run at the same time on one A100 |
| 2 | **Linear probe on the frozen vision encoder**: can the features the adapter receives tell edited from unedited images? | the paper argued the frozen encoder limits edit detection; this measures it | about 15 min |
| 3 | **Patient-level bootstrap** of the paper's main comparisons | several images can come from one patient; the case-level intervals may be too narrow | CPU, about 20 min |

Open it on an **A100** runtime and choose **Run all**. Nothing to set. Every step resumes: a second run skips what is
done. The report is published to Drive at the end (`results/29_review_checks_report.md`).
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        c[7],                                   # S1_STEPS, test_all, BATCH
        md("## 1. Factorial ablation: the two missing arms, trained together on one GPU"),
        code(f"""
ARGS = {{'ctrl': f'{ctrl}', 'ins': f'{ins}'}}
import threading, subprocess, time, shutil, sys
def train_and_test(arm):
    name = f'v4q_{{arm}}_s0'
    out = f'{{ADAPTERS}}/{{name}}'
    if not os.path.exists(f'{{out}}/final/adapter_config.json'):
        a = ARGS[arm]
        !python scripts/train_sft.py --model {BASE} {{a}} --seed 0 --out {{out}}
    done = json.load(open(f'{{out}}/state.json'))['opt_step']
    if abs(done - S1_STEPS) > 0.02 * S1_STEPS:
        raise SystemExit(f'{{name}} took {{done}} steps, stage 1 took {{S1_STEPS}}: not like-for-like, stop and report this')
    test_all('{BASE}', f'{{out}}/final', name, heldout=True)
os.environ['OMP_NUM_THREADS'] = str(max(2, (os.cpu_count() or 8) // 2))
errors = []
def guarded(arm):
    try:
        train_and_test(arm)
    except BaseException as e:      # noqa: BLE001 - reported after both arms have finished
        errors.append(f'{{arm}}: {{str(e)[:300]}}')
threads = [threading.Thread(target=guarded, args=(arm,)) for arm in ('ctrl', 'ins')]
for t in threads:
    t.start()
for t in threads:
    t.join()
if errors:
    raise SystemExit(' | '.join(errors))
print('both arms trained and tested')
"""),
        md("## 2. Linear probe on the frozen vision encoder"),
        code(f"""
PROBE = f'{{RESULTS}}/encoder_probe'
if not os.path.exists(f'{{PROBE}}/probe.md'):
    REF = 'For comparison, a ResNet-18 fine-tuned on the same task separates random-removal from original views with test AUC 0.83 [0.80, 0.87] (paper, Section 5.4).'
    !python scripts/encoder_probe.py --model {BASE} --train {{TRAIN_V4_BASE}} --test {{TEST_VIEWS}} --out {{PROBE}} --per-kind 600 --reference '{{REF}}'
print(open(f'{{PROBE}}/probe.md').read())
"""),
        md("## 3. Patient-level bootstrap of the paper's comparisons (CPU)"),
        code(f"""
sets = [
    f"Main test, MedScope-4B vs nine frontier models=v4_final_test:{','.join(frontier)}:{{TEST_VIEWS}} {{TEST_NEG}}",
    f"Main test, recipe vs ablation arms=v4q_cf_s0_test:v4q_nocf_s0_test,v4q_nocfabs_s0_test,v4q_tgt_s0_test,v4q_ctrl_s0_test,v4q_ins_s0_test:{{TEST_VIEWS}} {{TEST_NEG}}",
    f"External centres, MedScope-4B vs flagships=v4_final_ext:v2_gpt6astra_ext,v2_claudeopus_ext,v2_gemini_ext:{{EXT_VIEWS}}",
    f"Fresh internal, MedScope-4B vs flagships=v4_final_fresh:v2_gpt6astra_fresh,v2_claudeopus_fresh,v2_gemini_fresh:{{FRESH}}",
    f"Fresh external, MedScope-4B vs flagships=v4_final_ext2:v2_gpt6astra_ext2,v2_claudeopus_ext2,v2_gemini_ext2:{{EXT2}}",
]
import shlex
!python scripts/cluster_bootstrap.py --results {{RESULTS}} {{' '.join('--set ' + shlex.quote(x) for x in sets)}} --out {{RESULTS}}/patient_bootstrap.md
"""),
        md("## 4. Summaries and report"),
        code(r"""
!python scripts/inpainter_summary.py --results {RESULTS} --inpainters telea transplant diffusion --model 'Recipe (control edits + insertions)=v4q_cf_s0_test' --model 'Control edits, no insertions=v4q_ctrl_s0_test' --model 'Insertions, no control edits=v4q_ins_s0_test' --model 'Erasures only=v4q_tgt_s0_test' --model 'Without CF=v4q_nocf_s0_test' --ref 'Recipe (control edits + insertions)' --training-tools lama transplant --out {RESULTS}/inpainters_factorial.md
"""),
        publish("MedScope report - 29 review checks", f"""
    ('Factorial ablation, main test: recipe vs each arm (paired)', significance_table(RESULTS, 'v4q_cf_s0_test', ['v4q_ctrl_s0_test', 'v4q_ins_s0_test', 'v4q_tgt_s0_test', 'v4q_nocf_s0_test'])),
    ('Factorial ablation, main test: control edits vs insertions (paired)', significance_table(RESULTS, 'v4q_ctrl_s0_test', ['v4q_ins_s0_test', 'v4q_tgt_s0_test'])),
    ('Factorial ablation, external centres: recipe vs each arm', significance_table(RESULTS, 'v4q_cf_s0_ext', ['v4q_ctrl_s0_ext', 'v4q_ins_s0_ext', 'v4q_tgt_s0_ext'])),
    ('Factorial ablation, fresh external: recipe vs each arm', significance_table(RESULTS, 'v4q_cf_s0_ext2', ['v4q_ctrl_s0_ext2', 'v4q_ins_s0_ext2', 'v4q_tgt_s0_ext2'])),
    ('Held-out inpainting tools, all five arms', read_text(f'{{RESULTS}}/inpainters_factorial.md')),
    ('Linear probe on the frozen vision encoder', read_text(f'{{RESULTS}}/encoder_probe/probe.md')),
    ('Patient-level bootstrap', read_text(f'{{RESULTS}}/patient_bootstrap.md')),
"""),
    ]


def nb30_audit() -> list[dict]:
    """One ZIP for an auditor without repository or Drive access: repository snapshot, git history, the reports and every
    evaluation run's metrics and rescored per-view outcomes (transcripts and adapters are left out)."""
    return [
        md("""
# MedScope 30: audit package

Builds one ZIP that lets a reviewer without access to GitHub or Drive trace every number in the paper:

- the repository at its current commit (code, notebooks, docs, paper source), plus `git log` and the full history of
  the pre-registration file (`git log -p`), with commit hashes and dates;
- the reports behind the tables: notebooks 23, 24, 25, 26, 26b, 27, 29 and the seed, inpainter, probe and
  patient-bootstrap summaries;
- every evaluation run under `results/`: `summary.json` (metrics with bootstrap CIs), `report.md`, `scored.jsonl`
  (one rescored row per view: action, correctness, reward, claims), `outcomes.jsonl` and `transcripts.jsonl` (every
  model reply, so answers can be re-parsed);
- the view manifests of every split (`views*.jsonl`, `negatives*.jsonl`: view ids, case ids, patient or near-copy
  group ids, questions, answers, lesion boxes; image paths but no images), so splits, patient mapping and the
  patient-level bootstrap can be rerun;
- the encoder probe's cached features (`features_*.npz`), so the probe can be refitted without a GPU.

Model adapters and images are left out (in Drive and the public datasets). The reader-study answer key is left out
while readers are blinded.

**Runtime:** CPU. About 10 minutes. The ZIP is written to `MyDrive/medscope/audit/`; download it from Drive and send
it to the reviewer with `docs/reviews/RESPONSE.md`. Manifests that only ever existed in a Colab session (the test-only
paraphrases, the SIIM original-resolution and v4.1 sets) are rebuilt where that is deterministic (paraphrases) and
otherwise reconstructed from the runs' own transcripts (view id, case id, kind, question, gold answer; no lesion box
or patient id), so every run can at least be re-judged.
""" + SECRETS_NOTE),
        code(SETUP), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
# manifests that lived only in a session: rebuild the paraphrases (deterministic), reconstruct the rest from transcripts
import glob
PARA = f'{V4}/paraphrase/views.jsonl'
if not os.path.exists(PARA):
    !python scripts/paraphrase_views.py --views {TEST_VIEWS} {TEST_NEG} --out {PARA}
from medscope.eval.runner import read_jsonl
REC = f'{WORK}/reconstructed'
known = {json.loads(l)['view_id'] for f in glob.glob(f'{WORK}/**/views*.jsonl', recursive=True) + glob.glob(f'{WORK}/**/negatives*.jsonl', recursive=True) + glob.glob(f'{DRIVE}/slake/negatives/*.jsonl') + glob.glob(f'{DRIVE}/inpaint_test/*/views.jsonl') for l in open(f) if l.strip()}
n_rec = 0
for run in sorted(d for d in glob.glob(f'{RESULTS}/*') if os.path.isdir(d)):
    tr = read_jsonl(f'{run}/transcripts.jsonl') if os.path.exists(f'{run}/transcripts.jsonl') else []
    missing = [t for t in tr if t['view_id'] not in known]
    if tr and len(missing) > 0.5 * len(tr):
        cases = {o['view_id']: o['case_id'] for o in read_jsonl(f'{run}/scored.jsonl' if os.path.exists(f'{run}/scored.jsonl') else f'{run}/outcomes.jsonl')}
        os.makedirs(f'{REC}/{os.path.basename(run)}', exist_ok=True)
        with open(f'{REC}/{os.path.basename(run)}/views.jsonl', 'w') as f:
            for t in tr:
                f.write(json.dumps({'view_id': t['view_id'], 'case_id': cases.get(t['view_id']), 'kind': t['kind'], 'question': t['question'], 'answer': t['gold'], 'reconstructed_from': 'transcripts.jsonl'}) + '\n')
        n_rec += 1
print(f'{n_rec} runs with session-only manifests reconstructed under {REC}')
"""),
        code(r"""
import glob, zipfile, time
commit = git('rev-parse', '--short', 'HEAD', cwd='/content/medscope').stdout.strip()
AUD = f'{DRIVE}/audit'
os.makedirs(AUD, exist_ok=True)
zpath = f'{AUD}/medscope_audit_{commit}_{time.strftime("%Y%m%d")}.zip'
skip_dirs = ('.git', '__pycache__', '.ipynb_checkpoints')
n_runs = 0
with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
    # 1. repository snapshot and history
    for root, dirs, files in os.walk('/content/medscope'):
        dirs[:] = [d for d in dirs if d not in skip_dirs]
        for f in files:
            full = os.path.join(root, f)
            z.write(full, 'repo/' + os.path.relpath(full, '/content/medscope'))
    z.writestr('history/git_log.txt', git('log', '--format=%H %ci %an %s', cwd='/content/medscope').stdout)
    z.writestr('history/preregistration_history.patch', git('log', '-p', '--format=commit %H%n%ci%n%s%n', '--',
                                                            'docs/PREREGISTRATION_v4.md', cwd='/content/medscope').stdout)
    z.writestr('history/HEAD.txt', commit + '\n')
    # 2. reports and summaries at the top of results/
    for f in sorted(glob.glob(f'{RESULTS}/*.md') + glob.glob(f'{RESULTS}/*.json') + glob.glob(f'{RESULTS}/*.txt')):
        z.write(f, 'results/' + os.path.basename(f))
    # 3. every run: metrics, report, rescored rows, raw outcomes
    for run in sorted(d for d in glob.glob(f'{RESULTS}/*') if os.path.isdir(d)):
        kept = [f for f in ('summary.json', 'report.md', 'scored.jsonl', 'outcomes.jsonl', 'transcripts.jsonl')
                if os.path.exists(f'{run}/{f}')]
        for f in kept:
            z.write(f'{run}/{f}', f'results/{os.path.basename(run)}/{f}')
        for sub in ('probe.md', 'probe.json', 'features_train.npz', 'features_test.npz'):   # the encoder probe folder
            if os.path.exists(f'{run}/{sub}'):
                z.write(f'{run}/{sub}', f'results/{os.path.basename(run)}/{sub}')
        n_runs += bool(kept)
    # 3b. view manifests of every split: ids, patient/group ids, questions, answers, boxes (image paths, no images)
    n_man = 0
    for f in sorted(set(glob.glob(f'{WORK}/**/views*.jsonl', recursive=True) + glob.glob(f'{WORK}/**/negatives*.jsonl', recursive=True)
                        + glob.glob(f'{WORK}/**/views_negatives*.jsonl', recursive=True) + glob.glob(f'{DRIVE}/slake/negatives/*.jsonl'))):
        z.write(f, 'manifests/' + os.path.relpath(f, '/content').replace('drive/MyDrive/medscope/', 'drive_'))
        n_man += 1
    for f in glob.glob(f'{DRIVE}/inpaint_test/*/views.jsonl'):
        z.write(f, 'manifests/inpaint_test/' + f.split('/')[-2] + '/views.jsonl')
        n_man += 1
    # 4. the reader-study key stays out (it would unblind the readers); say so
    z.writestr('README_AUDIT.txt', f'''MedScope audit package, repository commit {commit}.
repo/       the repository at this commit (code, notebooks, docs, paper/method_paper.tex and .pdf)
history/    git log of every commit; the full patch history of docs/PREREGISTRATION_v4.md
results/    every evaluation run: summary.json (metrics, 95% bootstrap CIs), report.md, scored.jsonl (one rescored
            row per view), outcomes.jsonl (raw), transcripts.jsonl (every model reply); the reports of notebooks
            23-34 at the top level (crosswalk.md, v5_confirmation.md, v6_confirmation.md included);
            results/encoder_probe/features_*.npz = the probe's cached encoder features
manifests/  the view manifests of every split (view id, case id, patient or near-copy group id, kind, question,
            answer, lesion box, image path). Images are not included: they are the public datasets' own files.
            manifests/work/reconstructed/<run>/views.jsonl: runs whose manifests existed only in a Colab session (SIIM
            original-resolution and v4.1 sets), rebuilt from the run's transcripts (no lesion box, no patient id):
            enough to re-judge answers, not boxes. Paraphrase manifests are rebuilt deterministically.
Pre-registrations: repo/docs/PREREGISTRATION_v4.md, _v5.md, _v6.md with their git history in history/git_log.txt.
Not included: model adapters (in Drive) and the reader-study answer key (would unblind readers).
Historical runs: the four neg_* runs (notebook 02b, October 2026) were summarised on an earlier 181-view version of
the natural-negative set; their outcomes.jsonl holds 218 rows from the later set. They are not used in the paper.
Run names: v4_final_* = the selected model; v2_<model>_<set> = comparators; v4q_<arm>_s<seed>_<set> = stage-1 arms;
v4mg_* = MedGemma arms; *_inp_<tool>_* = held-out inpainting tools. Sets: test (main), ext (external centres),
fresh (fresh internal), ext2 (fresh external), vqa, notools.
''')
print(f'{zpath}: {os.path.getsize(zpath) / 2**20:.0f} MB, {n_runs} runs, {n_man} manifests')
"""),
    ]


def nb31_crosswalk() -> list[dict]:
    """Do any two sets share an image? Pixel-level crosswalk across every split and cohort (CPU)."""
    return [
        md("""
# MedScope 31: cross-set crosswalk

The audit confirmed that no case id or patient/group id is shared between training, validation and the four
evaluation cohorts. Ids do not cross datasets, though, and some sources share an origin: SIIM-ACR (fresh external)
and ChestX-Det (training and main test) both draw on NIH ChestX-ray14. This notebook compares the images themselves:
a 64-bit difference hash of every unedited image (originals and lesion-free images) in every set, every hash
within 8 bits of a hash in another set confirmed by pixel correlation at 64 px, reported at two tiers (same image:
within 4 bits and correlation >= 0.98, the repository's near-copy test; near: within 8 bits and >= 0.90), plus the
case-id and patient/group-id overlap between every pair of sets.

Sets: training (base, transplant and insertion pools, lesion-free training images), validation, main test, external
centres, fresh internal, fresh external.

**Runtime:** CPU only. About 10-20 minutes (hashing about 15,000 images). Writes `results/crosswalk.md` and
publishes a report.
""" + SECRETS_NOTE),
        code(SETUP), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
import shlex
sets = [f'Training={TRAIN_V4} {TRAIN_NEG_V4}', f'Validation={VAL_V4} {VAL_NEG_V4}', f'Main test={TEST_VIEWS} {TEST_NEG}',
        f'External centres={EXT_VIEWS}', f'Fresh internal={FRESH}', f'Fresh external={EXT2}']
!python scripts/crosswalk.py {' '.join('--set ' + shlex.quote(x) for x in sets)} --out {RESULTS}/crosswalk.md
"""),
        publish("MedScope report - 31 crosswalk", f"""
    ('Cross-set crosswalk', read_text(f'{{RESULTS}}/crosswalk.md')),
"""),
    ]


def nb32_comparators() -> list[dict]:
    """Comparator sensitivity on the 150-case subset: the providers' highest image-processing setting, and each
    flagship's own free reply with no action format (the plain prompt)."""
    return [
        md("""
# MedScope 32: comparator sensitivity (API, CPU runtime)

Two settings the review asked about, on the same 150 main-test cases as the cautious, few-shot and highest-reasoning
checks, for the three flagships:

1. **Highest image-processing setting.** Every model receives the same PNG (long side at most 768 px, the size the
   benchmark images are stored at). OpenAI and Gemini also choose how finely they process an image: this arm sets
   OpenAI's image detail to `high` and Gemini's media resolution to `high`. Anthropic has no such setting (an image
   up to 1568 px is processed as sent), so its main run already uses its highest setting.
2. **Plain prompt.** The flagship's own free reply to the generic VQA prompt, no action format and no tools, read as
   prose by the same parser as the open models' plain-prompt runs (paper, Section 5.5).

Each arm is compared with the same model's standard run on the same cases, and with MedScope-4B on the same cases.

**Runtime:** CPU; about 1-2 hours; about $30-50 in API fees. Colab secrets `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
`GEMINI_API_KEY`, all three with Notebook access switched on (the notebook stops if one is missing). Every run resumes;
finished runs are skipped.
""" + SECRETS_NOTE),
        code(SETUP), code(RESTORE_ALL),
        code(r"""
for name in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(name):
        os.environ[name] = secret(name)
FLAGSHIPS = [('gpt6astra', 'openai', 'gpt-6-astra'), ('claudeopus', 'anthropic', 'claude-opus-5-5'),
             ('gemini', 'gemini', 'gemini-4-argon')]
missing = [k for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY') if not os.environ.get(k)]
assert not missing, f'add these Colab secrets (key icon in the sidebar) and switch on Notebook access, then rerun: {missing}'
DETAIL = [f for f in FLAGSHIPS if f[1] != 'anthropic']
print('models:', [m for _, _, m in FLAGSHIPS])
"""),
        md("## 1. Highest image-processing setting (OpenAI, Gemini)"),
        code(r"""
for tag, p, m in DETAIL:
    !python scripts/evaluate.py --api {p} --model {m} --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --image-detail high --out {RESULTS}/v2_detail_{tag}_test --name {p}-{m}-detail --split test --batch-size 8 | tail -4
"""),
        md("## 2. Plain prompt: the model's own free reply, no tools (one cell per model; a finished run is skipped)"),
        code(r"""
!python scripts/evaluate.py --api openai --model gpt-6-astra --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --prompt plain --out {RESULTS}/v2_plain_gpt6astra_test --name openai-gpt-6-astra-plain --split test --batch-size 8 | tail -4
"""),
        code(r"""
!python scripts/evaluate.py --api anthropic --model claude-opus-5-5 --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --prompt plain --out {RESULTS}/v2_plain_claudeopus_test --name anthropic-claude-opus-5-5-plain --split test --batch-size 8 | tail -4
"""),
        code(r"""
!python scripts/evaluate.py --api gemini --model gemini-4-argon --views {TEST_VIEWS} {TEST_NEG} --limit-cases 150 --prompt plain --out {RESULTS}/v2_plain_gemini_test --name gemini-gemini-4-argon-plain --split test --batch-size 8 | tail -4
"""),
        md("## 3. Report"),
        publish("MedScope report - 32 comparator sensitivity", """
    ('Highest image-processing setting vs the default, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_detail_{t}_test', [f'v2_{t}_test']) for t, _, _ in DETAIL)),
    ('Plain prompt vs the agent prompt, same model, same 150 cases', '\\n\\n'.join(significance_table(RESULTS, f'v2_plain_{t}_test', [f'v2_{t}_test']) for t, _, _ in FLAGSHIPS)),
    ('MedScope-4B vs flagships at their highest image setting (paired, 150 cases)', significance_table(RESULTS, 'v4_final_test', [f'v2_detail_{t}_test' for t, _, _ in DETAIL])),
    ('MedScope-4B vs flagships with the plain prompt (paired, 150 cases)', significance_table(RESULTS, 'v4_final_test', [f'v2_plain_{t}_test' for t, _, _ in FLAGSHIPS])),
"""),
    ]


AUTO_RELEASE = r"""
# unattended run: on any error, or when the last cell finishes, release the GPU so it does not sit idle
import traceback
from google.colab import runtime
def _release_on_error(shell, etype, value, tb, tb_offset=None):
    shell.showtraceback((etype, value, tb), tb_offset=tb_offset)
    print('\n*** This step failed; releasing the GPU runtime. The outputs above stay in the notebook. ***', flush=True)
    import time; time.sleep(5)
    runtime.unassign()
get_ipython().set_custom_exc((BaseException,), _release_on_error)
print('auto-release armed: the runtime frees itself on failure and at the end')
"""


def nb33_v5(part: str):
    """Notebook 33: the pre-registered v5 checks. part 'unm' trains the unmatched-control arm, 'dpo' the removal-based
    DPO baseline (one GPU each, run in parallel), 'report' evaluates the pre-registered rules on a CPU."""
    unm = ("--views {V4}/unmatched/views.jsonl --negatives {TRAIN_NEG_V4} "
           "--kinds original target_removal random_removal natural_negative degraded --epochs 3 --max-steps {S1_STEPS} "
           "--schedule-steps {S1_TOTAL} --mode agentic --window-prob 0.3 --small-zoom --oversample-small 2 --paraphrase-prob 0.5")
    def build() -> list[dict]:
        c = nb25_v4_recipe()
        what = {"unm": "unmatched-control arm", "dpo": "removal-based DPO baseline", "report": "report"}[part]
        cells = [md(f"""
# MedScope 33{'a' if part == 'unm' else 'b' if part == 'dpo' else 'r'}: pre-registered v5 checks: {what}

`docs/PREREGISTRATION_v5.md` (committed before any of this ran) fixes two confirmatory comparisons:

- **C1, does matching matter?** The matched-control arm (`v4q_ctrl_s0`, notebook 29) against a new arm whose control
  edit is *unmatched*: an ellipse of half or twice the erasure's area, elsewhere, filled with the other training tool.
  Same cases, same other views, same steps and schedule; only the control differs.
- **C2, does the recipe beat the closest method?** The recipe (`v4q_cf_s0`) against removal-based preference training:
  the no-counterfactual stage-1 adapter (`v4q_nocf_s0`) continued with DPO on 8,000 erased / unedited / lesion-free
  pairs (chosen "absent" vs rejected "present" and the reverse). No control edits, no tools.

Primary endpoints, margins and decision rules are in the pre-registration; `scripts/v5_confirm.py` applies them
verbatim. Nothing changes the selected model.

**This notebook ({what}):** {'A100 runtime, about 7 hours (view building about 20 minutes, training about 4 hours, tests about 2.5 hours).' if part == 'unm' else 'A100 runtime, about 7 hours (reference pass about 40 minutes, DPO about 3.5 hours, tests about 2.5 hours).' if part == 'dpo' else 'CPU, a few minutes; run after 33a and 33b have finished.'}
Run all; nothing to set. Every step resumes.
""" + SECRETS_NOTE)]
        if part == "report":
            cells += [code(SETUP)]
        else:
            cells += [code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7]]
        cells.append(code(r"""
# the plan must predate the arms: print the commit that introduced it and stop if it is missing
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PREREGISTRATION_v5.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PREREGISTRATION_v5.md is not in the repository: do not train without the pre-registration'
print('pre-registration committed:', plan)
"""))
        if part == "unm":
            cells += [code(LAMA_CELL), md("## 1. Unmatched control views (cached on Drive after the first build)"),
                      code(r"""
UNM = f'{V4}/unmatched'
if not os.path.exists(f'{UNM}/views.jsonl') and os.path.exists(f'{DRIVE}/v4/unmatched.tar'):
    !tar -C {WORK} -xf {DRIVE}/v4/unmatched.tar
if not os.path.exists(f'{UNM}/views.jsonl'):
    !python scripts/unmatched_views.py --views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --out {UNM}
    !tar -C {WORK} -cf {DRIVE}/v4/unmatched.tar v4/unmatched
print(open(f'{UNM}/summary.json').read())
"""),
                      md("## 2. Train the unmatched-control arm and test it everywhere (held-out tools included)"),
                      code(f"""
name, out = 'v4q_unm_s0', f'{{ADAPTERS}}/v4q_unm_s0'
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    !python scripts/train_sft.py --model {BASE} {unm} --seed 0 --out {{out}}
done = json.load(open(f'{{out}}/state.json'))['opt_step']
if abs(done - S1_STEPS) > 0.02 * S1_STEPS:
    raise SystemExit(f'{{name}} took {{done}} steps, stage 1 took {{S1_STEPS}}: not like-for-like, stop and report this')
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
print('unmatched arm trained and tested')
""")]
        if part == "dpo":
            cells += [md("## 1. Removal-based DPO from the no-counterfactual stage-1 adapter, then test everywhere"),
                      code(f"""
assert os.path.exists(f'{{ADAPTERS}}/v4q_nocf_s0/final/adapter_config.json'), 'the no-CF stage-1 adapter (notebook 25) is missing'
name, out = 'v4q_dpo_s0', f'{{ADAPTERS}}/v4q_dpo_s0'
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    !python scripts/train_dpo.py --model {BASE} --init {{ADAPTERS}}/v4q_nocf_s0/final --views {{TRAIN_V4_BASE}} {{V4}}/train_tp/views.jsonl --negatives {{TRAIN_NEG_V4}} --pairs 8000 --beta 0.1 --lr 2e-5 --grad-accum 8 --seed 0 --out {{out}}
print(open(f'{{out}}/state.json').read())
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
print('DPO baseline trained and tested')
""")]
        cells += [md("## Pre-registered rules applied to whatever has finished"),
                  code(r"""
!python scripts/v5_confirm.py --results {RESULTS} --out {RESULTS}/v5_confirmation.md
"""),
                  publish("MedScope report - 33 v5 checks", """
    ('Pre-registered confirmation (C1 matching, C2 recipe vs removal-based DPO)', read_text(f'{RESULTS}/v5_confirmation.md')),
    ('All five stage-1 arms, main test (paired with the recipe)', significance_table(RESULTS, 'v4q_cf_s0_test', ['v4q_ctrl_s0_test', 'v4q_unm_s0_test', 'v4q_tgt_s0_test', 'v4q_dpo_s0_test', 'v4q_nocf_s0_test'])),
    ('All five stage-1 arms, fresh external (paired with the recipe)', significance_table(RESULTS, 'v4q_cf_s0_ext2', ['v4q_ctrl_s0_ext2', 'v4q_unm_s0_ext2', 'v4q_tgt_s0_ext2', 'v4q_dpo_s0_ext2', 'v4q_nocf_s0_ext2'])),
""")]
        if part != "report":
            cells.append(code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""))
        return cells
    return build


def nb34_v6(part: str):
    """Notebook 34: the pre-registered v6 checks. 'cfdpo' = preference training on top of the stage-1 recipe (C3);
    'dpo_s1' / 'dpo_s2' = the DPO baseline at seeds 1 and 2 (C2 over seeds); 'report' = the rules (CPU)."""
    what = {"cfdpo": "recipe + DPO (C3)", "dpo_s1": "DPO baseline, seed 1", "dpo_s2": "DPO baseline, seed 2", "report": "report"}[part]
    letter = {"cfdpo": "a", "dpo_s1": "b", "dpo_s2": "c", "report": "r"}[part]
    def build() -> list[dict]:
        c = nb25_v4_recipe()
        cells = [md(f"""
# MedScope 34{letter}: pre-registered v6 checks: {what}

`docs/PREREGISTRATION_v6.md` (committed before any of this ran) fixes:

- **C3, does preference training add to the recipe?** The stage-1 recipe adapter continued with removal-based DPO on
  the recipe's own pools, against the recipe alone. Pass rule: sensitivity on unedited lesions up by >= 0.03 with the
  interval excluding zero, erased-lesion claims not up by more than 0.03, on the fresh external set and the pooled
  held-out tools; ESG and net utility must not fall by more than 0.03.
- **C2 over seeds.** The DPO baseline at seeds 1 and 2 (from the no-CF stage-1 adapters of those seeds), so the
  recipe-vs-DPO comparison is three seeds against three; the verdict changes only if all three seed pairs agree.
- **Stage 4** (notebook 35, only if C3 passes): the same preference pass on the selected stage-3 model, adopted only
  by the validation rule written in the plan.

**This notebook ({what}):** {'A100, about 6 hours (reference pass about 45 minutes, DPO about 3.5 hours, tests about 1.5 hours).' if part != 'report' else 'CPU, a few minutes; run after 34a, 34b and 34c.'}
Run all; nothing to set. Every step resumes. The runtime frees itself on failure and at the end.
""" + SECRETS_NOTE)]
        if part == "report":
            cells += [code(SETUP)]
        else:
            cells += [code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7]]
        cells.append(code(r"""
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PREREGISTRATION_v6.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PREREGISTRATION_v6.md is not in the repository: do not train without the pre-registration'
print('pre-registration committed:', plan)
"""))
        if part == "cfdpo":
            cells += [md("## 1. Preference training on top of the stage-1 recipe, then test everywhere"),
                      code(f"""
RECIPE = f'{{ADAPTERS}}/v4_s1/final'     # the seed-0 recipe arm (run name v4q_cf_s0) is notebook 23's stage 1, stored as v4_s1
assert os.path.exists(f'{{RECIPE}}/adapter_config.json'), f'the stage-1 recipe adapter is missing: {{RECIPE}}'
name, out = 'v4q_cfdpo_s0', f'{{ADAPTERS}}/v4q_cfdpo_s0'
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    !python scripts/train_dpo.py --model {BASE} --init {{RECIPE}} --views {{TRAIN_V4}} --negatives {{TRAIN_NEG_V4}} --beta 0.1 --lr 2e-5 --grad-accum 8 --seed 0 --out {{out}}
print(open(f'{{out}}/state.json').read())
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
""")]
        if part in ("dpo_s1", "dpo_s2"):
            seed = part[-1]
            cells += [md(f"## 1. DPO baseline, seed {seed}, then test everywhere"),
                      code(f"""
assert os.path.exists(f'{{ADAPTERS}}/v4q_nocf_s{seed}/final/adapter_config.json'), 'the no-CF stage-1 adapter for seed {seed} (notebook 25) is missing'
name, out = 'v4q_dpo_s{seed}', f'{{ADAPTERS}}/v4q_dpo_s{seed}'
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    !python scripts/train_dpo.py --model {BASE} --init {{ADAPTERS}}/v4q_nocf_s{seed}/final --views {{TRAIN_V4_BASE}} {{V4}}/train_tp/views.jsonl --negatives {{TRAIN_NEG_V4}} --beta 0.1 --lr 2e-5 --grad-accum 8 --seed {seed} --out {{out}}
print(open(f'{{out}}/state.json').read())
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
""")]
        cells += [md("## Pre-registered rules applied to whatever has finished"),
                  code(r"""
!python scripts/v6_confirm.py --results {RESULTS} --out {RESULTS}/v6_confirmation.md
!python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md
"""),
                  publish("MedScope report - 34 v6 checks", """
    ('Pre-registered confirmation (C3 recipe + DPO, C2 over seeds, stage-4 rule)', read_text(f'{RESULTS}/v6_confirmation.md')),
    ('Measured API spend, all runs', read_text(f'{RESULTS}/api_cost.md')),
    ('Recipe + DPO vs recipe and vs DPO, main test', significance_table(RESULTS, 'v4q_cfdpo_s0_test', ['v4q_cf_s0_test', 'v4q_dpo_s0_test'])),
    ('Recipe + DPO vs recipe and vs DPO, fresh external', significance_table(RESULTS, 'v4q_cfdpo_s0_ext2', ['v4q_cf_s0_ext2', 'v4q_dpo_s0_ext2'])),
""")]
        if part != "report":
            cells.append(code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""))
        return cells
    return build


def nb35_cmcc_smoke() -> list[dict]:
    """Notebook 35a: smoke test of control-matched counterfactual consistency (CMCC), the control edit as a constraint."""
    c = nb25_v4_recipe()
    return [md("""
# MedScope 35a: smoke test of the paired-view objective (CMCC)

Supervised training sees the original, the erasure and the control edit as three independent samples; nothing in the
loss stops a model from reading "edited image" as a cue. `medscope/train/cmcc.py` puts the three views of a case into
one objective: the decision log-odds s(x) = log p(present reply | x) - log p(absent reply | x) must drop from the
control edit to the erasure by a margin (difference in differences, so an "edited" cue cancels), must not differ between
the original and the control edit (invariance), and the first tool action must be as likely on the control edit as on
the original (the agent must not look where the edit is). The trajectory loss is unchanged, so weights at zero is
plain SFT on the same cases.

**Smoke test, not a confirmation.** One arm, seed 0: the stage-1 recipe adapter (`v4_s1`) continued for about 3,000
triplet cases with the paired objective, then tested on every set including the held-out inpainting tools. The
matched-compute comparison is the C3 arm (the same adapter continued with removal-based DPO) and the recipe itself.
The signature that would justify a pre-registered v7 (three seeds, a noise-instead-of-inpaint arm, an inference-time
erase/sham probe): fewer erased-lesion claims on the held-out tools than the recipe (16.3%) and than C3 (24.4%),
fewer denials of control edits, and ESG at or above the recipe. If it is not there, the result is reported as such.

**This notebook:** A100, about 6 hours (training about 4.5 hours at roughly 5 s per case, tests about 1.5 hours).
The trainer replays one trajectory view per case, scores both candidate replies in one pass and prepares the next case
on the CPU while the GPU works; a checkpoint left by the earlier, slower trainer is discarded automatically. Run all;
nothing to set. Every step resumes. The runtime frees itself on failure and at the end.
""" + SECRETS_NOTE),
            code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7],
            md("## 1. Paired-view continuation of the stage-1 recipe adapter, then test everywhere"),
            code(f"""
RECIPE = f'{{ADAPTERS}}/v4_s1/final'
assert os.path.exists(f'{{RECIPE}}/adapter_config.json'), f'the stage-1 recipe adapter is missing: {{RECIPE}}'
name, out = 'v4q_cmcc_s0', f'{{ADAPTERS}}/v4q_cmcc_s0'
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    !python scripts/train_cmcc.py --model {BASE} --init {{RECIPE}} --views {{TRAIN_V4_BASE}} {{V4}}/train_tp/views.jsonl --cases 3000 --tau 2.0 --l-did 0.5 --l-inv 0.5 --l-act 0.5 --lr 2e-5 --grad-accum 8 --seed 0 --out {{out}}
print(open(f'{{out}}/state.json').read())
import json as _json
rows = [_json.loads(l) for l in open(f'{{out}}/train_log.jsonl')]
print('first/last logged step:', {{k: (round(rows[0][k], 2), round(rows[-1][k], 2)) for k in ('sft', 'did', 'inv', 'act', 's_o', 's_e', 's_c')}})
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
"""),
            md("## 2. Against the recipe and the matched-compute arms"),
            code(r"""
!python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md
"""),
            publish("MedScope report - 35a CMCC smoke test", """
    ('CMCC vs recipe, recipe + DPO (C3) and DPO, main test', significance_table(RESULTS, 'v4q_cmcc_s0_test', ['v4q_cf_s0_test', 'v4q_cfdpo_s0_test', 'v4q_dpo_s0_test'])),
    ('CMCC vs recipe, recipe + DPO (C3) and DPO, fresh external', significance_table(RESULTS, 'v4q_cmcc_s0_ext2', ['v4q_cf_s0_ext2', 'v4q_cfdpo_s0_ext2', 'v4q_dpo_s0_ext2'])),
    ('CMCC vs recipe and recipe + DPO (C3), held-out tool TELEA', significance_table(RESULTS, 'v4q_inp_telea_cmcc_s0_test', ['v4q_inp_telea_cf_s0_test', 'v4q_inp_telea_cfdpo_s0_test'])),
    ('CMCC vs recipe and recipe + DPO (C3), held-out tool transplant', significance_table(RESULTS, 'v4q_inp_transplant_cmcc_s0_test', ['v4q_inp_transplant_cf_s0_test', 'v4q_inp_transplant_cfdpo_s0_test'])),
    ('CMCC vs recipe and recipe + DPO (C3), held-out tool diffusion', significance_table(RESULTS, 'v4q_inp_diffusion_cmcc_s0_test', ['v4q_inp_diffusion_cf_s0_test', 'v4q_inp_diffusion_cfdpo_s0_test'])),
    ('Training log (CMCC)', read_text(f'{ADAPTERS}/v4q_cmcc_s0/train_log.jsonl')),
"""),
            code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb36_v7(part: str):
    """Notebook 36: the pre-registered v7 check C4. 'a'/'b'/'c' = seed 0/1/2, each training the CMCC arm and the
    matched-compute control from that seed's recipe adapter and testing both everywhere; 'r' = the rules (CPU)."""
    seed = {"a": 0, "b": 1, "c": 2}.get(part)
    recipe = {0: "v4_s1", 1: "v4q_cf_s1", 2: "v4q_cf_s2"}.get(seed)
    what = f"seed {seed}: CMCC and the matched-compute control" if part != "r" else "report"
    def build() -> list[dict]:
        c = nb25_v4_recipe()
        cells = [md(f"""
# MedScope 36{part}: pre-registered v7 check C4: {what}

`docs/PREREGISTRATION_v7.md` (committed before any of this ran) fixes the question the smoke test (notebook 35a)
could not answer: is the gain on unseen inpainting tools due to the paired-view objective, or to 3,000 more cases of
training on the same adapter? Two arms per seed, both continuing that seed's stage-1 recipe adapter on the same
3,000 triplet cases with the same replay (one trajectory view per case plus a lesion-free image every third case):

- **CMCC** (`v4q_cmccn_s{{seed}}`): replay + difference-in-differences margin + original/control invariance + first-action consistency.
- **Matched-compute control** (`v4q_sftc_s{{seed}}`): replay only, all three paired-view weights at zero.

Primary endpoint: erased-lesion claims on the pooled held-out tools (TELEA + diffusion), CMCC vs control, every seed
pair in the same direction and the pooled interval excluding zero; guards on lesion-free claims (main test) and on
ESG / net utility (fresh external). Rules in `scripts/v7_confirm.py`.

**This notebook ({what}):** {'one GPU (A100 or better), about 7-8 hours (CMCC about 2.5 h, control about 1.5 h, tests about 1.5 h each).' if part != 'r' else 'CPU, a few minutes; run after 36a, 36b and 36c (partial results give partial tables, no verdict).'}
Run all; nothing to set. Every step resumes. The runtime frees itself on failure and at the end.
""" + SECRETS_NOTE)]
        if part == "r":
            cells += [code(SETUP)]
        else:
            cells += [code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7]]
        cells.append(code(r"""
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PREREGISTRATION_v7.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PREREGISTRATION_v7.md is not in the repository: do not train without the pre-registration'
print('pre-registration committed:', plan)
"""))
        if part != "r":
            cells += [md(f"## 1. Seed {seed}: CMCC arm, then the matched-compute control, each tested everywhere"),
                      code(f"""
RECIPE = f'{{ADAPTERS}}/{recipe}/final'
assert os.path.exists(f'{{RECIPE}}/adapter_config.json'), f'the stage-1 recipe adapter for seed {seed} is missing: {{RECIPE}}'
COMMON = f'--model {BASE} --init {{RECIPE}} --views {{TRAIN_V4_BASE}} {{V4}}/train_tp/views.jsonl --negatives {{TRAIN_NEG_V4}} --neg-every 3 --cases 3000 --lr 2e-5 --grad-accum 8 --seed {seed}'
for name, weights in (('v4q_cmccn_s{seed}', '--tau 2.0 --l-did 0.5 --l-inv 0.5 --l-act 0.5'),
                      ('v4q_sftc_s{seed}', '--l-did 0 --l-inv 0 --l-act 0')):
    out = f'{{ADAPTERS}}/{{name}}'
    if not os.path.exists(f'{{out}}/final/adapter_config.json'):
        sh(f'python scripts/train_cmcc.py {{COMMON}} {{weights}} --out {{out}}')
    print(name, open(f'{{out}}/state.json').read())
    test_all('{BASE}', f'{{out}}/final', name, heldout=True)
""")]
        cells += [md("## Pre-registered rule applied to whatever has finished"),
                  code(r"""
!python scripts/v7_confirm.py --results {RESULTS} --out {RESULTS}/v7_confirmation.md
!python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md
"""),
                  publish(f"MedScope report - 36{part} v7 check C4", """
    ('Pre-registered confirmation (C4: CMCC vs matched-compute control, three seeds)', read_text(f'{RESULTS}/v7_confirmation.md')),
    ('Measured API spend, all runs', read_text(f'{RESULTS}/api_cost.md')),
""" + ("" if part == "r" else f"""
    ('Training log, CMCC seed {seed}', read_text(f'{{ADAPTERS}}/v4q_cmccn_s{seed}/train_log.jsonl')),
    ('Training log, control seed {seed}', read_text(f'{{ADAPTERS}}/v4q_sftc_s{seed}/train_log.jsonl')),
"""))]
        if part != "r":
            cells.append(code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""))
        return cells
    return build


def nb37_review() -> list[dict]:
    """Notebook 37 (CPU): the analyses the v0.16 review asked for, from stored per-view outcomes."""
    return [md("""
# MedScope 37: analyses for the v0.16 review (CPU)

From the stored per-view outcomes, no model is run (`scripts/review_fixes.py`):

- **A.** Fresh-external estimates with and without the one image shared with the validation set (SIIM case
  `siimext00119_ptx`), with SIIM-only denominators and the count of unedited pneumothorax films detected.
- **B.** Errors by asked finding (misses on unedited lesions, false claims on erased ones, healthy-image claims,
  referrals), MedScope-4B and the three flagships, main test and fresh external.
- **C.** Error at fixed coverage (100 / 90 / 80 / 70 %) ranked by stated confidence, with the referral share.
- **D.** Why the crosswalk hashed 491 image files for 507 main-test cases.

CPU, about 5 minutes. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(RESTORE_ALL), code(RESTORE_V4),
        code(r"""
!python scripts/review_fixes.py --results {RESULTS} --views {TEST_VIEWS} {TEST_NEG} --ext2-views {EXT2} --runs v4_final_test v2_gpt6astra_test v2_claudeopus_test v2_gemini_test v4q_cf_s0_test v4q_dpo_s0_test --ext2-runs v4_final_ext2 v2_gpt6astra_ext2 v2_claudeopus_ext2 v2_gemini_ext2 v4q_cf_s0_ext2 v4q_dpo_s0_ext2 --out {RESULTS}/review_v016.md
"""),
        publish("MedScope report - 37 review analyses", """
    ('Analyses for the v0.16 review', read_text(f'{RESULTS}/review_v016.md')),
"""),
    ]


def nb38_recipe_heldout_seeds() -> list[dict]:
    """Notebook 38 (GPU): held-out-tool tests of the recipe adapters at seeds 1 and 2, so the longer-training
    observation from C4 can be paired by seed."""
    c = nb25_v4_recipe()
    return [md("""
# MedScope 38: recipe adapters at seeds 1 and 2 on the held-out tools (GPU)

The v7 control arms (`v4q_sftc_s*`, the recipe continued with replay only) claimed fewer erased lesions on the
unseen inpainting tools than the recipe; but the recipe's held-out figure exists only at seed 0. This notebook runs
the TELEA and diffusion held-out tests for `v4q_cf_s1` and `v4q_cf_s2` (the main, external and fresh sets were run
in notebook 25), so `scripts/v7_confirm.py` can pair control against recipe at each seed.

**Needs:** one GPU, about 1.5 hours. Run all; nothing to set. The runtime frees itself on failure and at the end.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7],
        code(f"""
for seed in (1, 2):
    adapter = f'{{ADAPTERS}}/v4q_cf_s{{seed}}/final'
    assert os.path.exists(f'{{adapter}}/adapter_config.json'), f'missing recipe adapter for seed {{seed}}: {{adapter}}'
    for tool in ('telea', 'diffusion'):
        name = f'v4q_inp_{{tool}}_cf_s{{seed}}_test'
        if os.path.exists(f'{{RESULTS}}/{{name}}/summary.json'):
            print('done already:', name); continue
        sh(f"python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{INP}}/{{tool}}/views.jsonl --vocab-from {{TEST_VIEWS}} {{TEST_NEG}} --out {{RESULTS}}/{{name}} --name v4q_cf_s{{seed}} --split test --batch-size {{BATCH}}")
!python scripts/v7_confirm.py --results {{RESULTS}} --out {{RESULTS}}/v7_confirmation.md
"""),
        publish("MedScope report - 38 recipe held-out seeds", """
    ('Pre-registered v7 confirmation, with recipe at every seed in the supporting section', read_text(f'{RESULTS}/v7_confirmation.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb39_pilot(part: str):
    """Notebook 39: the v9 pilots (docs/PILOTS_v9.md). 'a' = rank-64 adapters with and without the vision encoder
    (lead 2); 'b' = GRPO continuation of the recipe with the cost matrix as reward (lead 3)."""
    def build() -> list[dict]:
        c = nb25_v4_recipe()
        V = "r64vl" if part == "d" else "r64v"
        head = {"a": "can the model learn to see more? (rank 64, with and without adapting the vision encoder)",
                "d": "the vision adapters again, at a tenth of the learning rate (one declared retry)",
                "b": "reinforcement learning with the cost matrix as reward (GRPO)"}[part]
        body = {"a": """
Every arm so far trained a rank-16 adapter on the language model with the vision encoder frozen, so none could change
what the model perceives; the paper's main weakness is perception (0 of 48 pneumothorax films, fewer real lesions
found than the frontier models at new centres). Two stage-1 arms at seed 0, the pre-registered recipe otherwise
unchanged:

- `v4q_r64_s0`: rank 64, vision encoder frozen (the capacity control)
- `v4q_r64v_s0`: rank 64, with adapters on the vision encoder and projector as well

**Needs:** a G4 runtime (RTX PRO 6000, 96 GB) is best: both arms train at the same time, about 5-6 hours in all.
On a 40 GB A100 the arms run one after the other, about 16 hours. If the session ends or you switch GPU, run it
again: every step resumes from its last checkpoint.""",
                "d": """
In pilot 39a the arm with adapters on the vision encoder (`v4q_r64v_s0`) ended up answering from the question's
wording alone (ESG 0.000 everywhere). Notebook 39c showed the saved adapter loads correctly, so the collapse is real.
The likely cause: the vision adapters were trained at the language model's learning rate (2e-4), which is high for a
pretrained vision encoder and can wreck its features. This is the one retry declared in `docs/PILOTS_v9.md` before
it ran:

- `v4q_r64vl_s0`: rank 64 with vision adapters, vision adapters at 2e-5 (a tenth), everything else as in 39a

compared with the frozen-vision arm `v4q_r64_s0` and the recipe, same go signal. No further settings are tried
whatever the outcome.

**Needs:** a G4 runtime (RTX PRO 6000, 96 GB), about 3-4 hours from the start; an A100 works but takes about 8
(a first run on an A100 80 GB did 8-9 steps a minute). If the session ends or you stop it, run it again: training
resumes from its last checkpoint, and on a 70 GB+ GPU the six test sets then run three at a time.

**Check in the first minutes:** the training output must show `LoRA rank 64, vision adapted: True` and
`learning rate: ... at 2.0e-04, ... at 2.0e-05`.""",
                "b": """
The seed-0 recipe adapter continued with GRPO: the agent runs its own sampled episodes, each is scored by the cost
matrix, and episodes that score above their group are made more likely. 150 steps, up to 12 groups drawn per step
until 4 have signal, 4 episodes per group, lesion-free images mixed in at 20%, KL weight 0.05 to the starting
adapter. Brain MRI cases are left out of the reward (the one reader so far questioned those erasures). Compared with
the replay-only continuation `v4q_sftc_s0` and the recipe.

**Needs:** a G4 runtime (RTX PRO 6000, 96 GB) is best: a whole step's episodes are generated in one batch, about
3-4 hours in all. On a 40 GB A100 about 9-11 hours. If the session ends, run it again: every step resumes."""}[part]
        cells = [md(f"""
# MedScope 39{part}: v9 pilot: {head}

A **pilot** (`docs/PILOTS_v9.md`, committed before this ran): one seed, exploratory, on test sets already used. A go
signal here justifies a confirmatory run with three seeds and a matched control, nothing more.
{body}
Run all; nothing to set. The runtime frees itself on failure and at the end.
""" + SECRETS_NOTE),
                 code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7],
                 code(r"""
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PILOTS_v9.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PILOTS_v9.md is not in the repository'
print('pilot plan committed:', plan)
""")]
        if part in "ad":
            arms = {"a": "(('v4q_r64_s0', '--lora-r 64'), ('v4q_r64v_s0', '--lora-r 64 --lora-vision'))",
                    "d": "(('v4q_r64vl_s0', '--lora-r 64 --lora-vision --vision-lr-scale 0.1'),)"}[part]
            lead2 = "pilot_v9_lead2.md" if part == "a" else "pilot_v9_lead2_retry.md"
            title = {"a": "## 1. Train and test the two arms, both at once on this GPU", "d": "## 1. Train and test the retry arm"}[part]
            pub = lambda t: t.replace("r64v_s0", V + "_s0").replace("pilot_v9_lead2.md", lead2)  # noqa: E731
            cells += [md(title),
                      code(f"""
import threading, subprocess, shutil, sys, time
S1 = f'{S1_ARGS}'
ARMS = {arms}
# Both arms run as separate processes on the one GPU (each needs about 20-30 GB; a 40 GB A100 runs them one after
# the other instead). Nothing about either arm's training changes: same samples, same order, same steps.
PARALLEL = GPU_GB >= 70 and len(ARMS) > 1
os.environ['OMP_NUM_THREADS'] = str(max(2, (os.cpu_count() or 8) // (2 if PARALLEL else 1)))
def start_mps():        # NVIDIA MPS: the two processes' GPU kernels run at the same time instead of taking turns
    if not PARALLEL or not shutil.which('nvidia-cuda-mps-control'):
        return False
    env = {{'CUDA_MPS_PIPE_DIRECTORY': '/tmp/mps_pipe', 'CUDA_MPS_LOG_DIRECTORY': '/tmp/mps_log'}}
    for d in env.values():
        os.makedirs(d, exist_ok=True)
    os.environ.update(env)
    subprocess.run(['nvidia-cuda-mps-control', '-d'], capture_output=True)
    ok = subprocess.run([sys.executable, '-c', 'import torch; x = torch.ones(1024, device="cuda"); print(float(x.sum()))'],
                        capture_output=True, text=True, timeout=300).returncode == 0
    if not ok:
        subprocess.run('echo quit | nvidia-cuda-mps-control', shell=True, capture_output=True)
        for k in env:
            os.environ.pop(k, None)
    return ok
print(f'GPU memory {{round(GPU_GB)}} GB | arms at once: {{2 if PARALLEL else 1}} | CPU threads per arm: {{os.environ["OMP_NUM_THREADS"]}} | MPS:', 'on' if start_mps() else 'off')
stop = threading.Event()
def gpu_monitor():
    while not stop.wait(300):
        q = subprocess.run(['nvidia-smi', '--query-gpu=utilization.gpu,memory.used,memory.total', '--format=csv,noheader'],
                           capture_output=True, text=True).stdout.strip()
        print(time.strftime('%H:%M'), 'GPU util, memory used, memory total:', q, flush=True)
threading.Thread(target=gpu_monitor, daemon=True).start()
def tests(model, adapter, name):
    # the six test sets are independent of each other: with one arm on a 70 GB+ GPU, three run at a time
    # (same commands and replies as one after the other; a finished set is skipped on a rerun)
    workers = 3 if GPU_GB >= 70 and len(ARMS) == 1 else 1
    if workers == 1:
        return test_all(model, adapter, name, heldout=True)
    from concurrent.futures import ThreadPoolExecutor
    head, rest = name.split('_', 1)
    sets = [('test', f'{{TEST_VIEWS}} {{TEST_NEG}}', '', f'{{name}}_test'), ('ext', EXT_VIEWS, '', f'{{name}}_ext'), ('ext2', EXT2, '', f'{{name}}_ext2')]
    sets += [('test', f'{{INP}}/{{t}}/views.jsonl', f'--vocab-from {{TEST_VIEWS}} {{TEST_NEG}}', f'{{head}}_inp_{{t}}_{{rest}}_test') for t in ('telea', 'transplant', 'diffusion')]
    cmds = [f'python scripts/evaluate.py --model {{model}} --adapter {{adapter}} --views {{views}} {{extra}} --out {{RESULTS}}/{{run}} --name {{name}} --split {{split}} --batch-size {{BATCH}}'
            for split, views, extra, run in sets]
    print('testing', len(cmds), 'sets,', workers, 'at a time')
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(sh, cmds))
errors = []
def run_arm(name, extra):
    try:
        out = f'{{ADAPTERS}}/{{name}}'
        if not os.path.exists(f'{{out}}/final/adapter_config.json'):
            sh(f'python scripts/train_sft.py --model {BASE} {{S1}} {{extra}} --seed 0 --out {{out}}')
        done = json.load(open(f'{{out}}/state.json'))['opt_step']
        assert abs(done - S1_STEPS) <= 0.02 * S1_STEPS, f'{{name}} took {{done}} steps, stage 1 took {{S1_STEPS}}: not like-for-like'
        tests('{BASE}', f'{{out}}/final', name)
    except BaseException as e:      # noqa: BLE001 - reported after both arms have finished
        errors.append(f'{{name}}: {{e}}')
if PARALLEL:
    threads = [threading.Thread(target=run_arm, args=a) for a in ARMS]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
else:
    for a in ARMS:
        run_arm(*a)
stop.set()
if errors:
    raise SystemExit('failed: ' + ' | '.join(str(e)[:300] for e in errors))
"""),
                      md("## 2. Against the recipe"),
                      code(pub(r"""
!python scripts/review_fixes.py --results {RESULTS} --views {TEST_VIEWS} {TEST_NEG} --ext2-views {EXT2} --runs v4q_cf_s0_test v4q_r64_s0_test v4q_r64v_s0_test --ext2-runs v4q_cf_s0_ext2 v4q_r64_s0_ext2 v4q_r64v_s0_ext2 --out {RESULTS}/pilot_v9_lead2.md
""")),
                      publish("MedScope report - 39a pilot: vision adapters" if part == "a" else "MedScope report - 39d pilot: vision adapters, gentle learning rate", pub("""
    ('Rank 64 + vision adapters vs rank 64 and the recipe, main test', significance_table(RESULTS, 'v4q_r64v_s0_test', ['v4q_r64_s0_test', 'v4q_cf_s0_test'])),
    ('Rank 64 + vision adapters vs rank 64 and the recipe, fresh external', significance_table(RESULTS, 'v4q_r64v_s0_ext2', ['v4q_r64_s0_ext2', 'v4q_cf_s0_ext2'])),
    ('Rank 64 + vision adapters vs rank 64 and the recipe, external centres', significance_table(RESULTS, 'v4q_r64v_s0_ext', ['v4q_r64_s0_ext', 'v4q_cf_s0_ext'])),
    ('Held-out tool TELEA', significance_table(RESULTS, 'v4q_inp_telea_r64v_s0_test', ['v4q_inp_telea_r64_s0_test', 'v4q_inp_telea_cf_s0_test'])),
    ('Held-out tool diffusion', significance_table(RESULTS, 'v4q_inp_diffusion_r64v_s0_test', ['v4q_inp_diffusion_r64_s0_test', 'v4q_inp_diffusion_cf_s0_test'])),
    ('SIIM pneumothorax detected, errors by finding, risk at fixed coverage', read_text(f'{RESULTS}/pilot_v9_lead2.md')),
"""))]
        else:
            cells += [md("## 1. GRPO continuation of the recipe, then test everywhere"),
                      code(f"""
RECIPE = f'{{ADAPTERS}}/v4_s1/final'
assert os.path.exists(f'{{RECIPE}}/adapter_config.json'), f'the stage-1 recipe adapter is missing: {{RECIPE}}'
name, out = 'v4q_grpo_s0', f'{{ADAPTERS}}/v4q_grpo_s0'
# views rolled out per generation batch: all 12 draws of a step at once on a 70 GB+ GPU (48 episodes in one batch),
# 4 at a time on a 40 GB card. The groups trained on follow the same draw-until-4-have-signal rule either way.
DRAW = 12 if GPU_GB >= 70 else 4
print('GPU memory', round(GPU_GB), 'GB | views per generation batch:', DRAW)
if not os.path.exists(f'{{out}}/final/adapter_config.json'):
    sh(f'python scripts/train_grpo.py --model {BASE} --init {{RECIPE}} --views {{TRAIN_V4_BASE}} {{V4}}/train_tp/views.jsonl --negatives {{TRAIN_NEG_V4}} --negative-share 0.2 --exclude-prefix lgg --steps 150 --views-per-step 4 --max-draws 12 --draw-batch {{DRAW}} --group-size 4 --lr 1e-5 --beta 0.05 --seed 0 --save-every 10 --out {{out}}')
print(open(f'{{out}}/state.json').read())
rows = [json.loads(l) for l in open(f'{{out}}/train_log.jsonl')]
print(len(rows), 'logged steps; first and last:', rows[0], rows[-1])
test_all('{BASE}', f'{{out}}/final', name, heldout=True)
"""),
                      md("## 2. Against the replay-only continuation and the recipe"),
                      publish("MedScope report - 39b pilot: GRPO", """
    ('GRPO vs replay-only continuation and the recipe, main test', significance_table(RESULTS, 'v4q_grpo_s0_test', ['v4q_sftc_s0_test', 'v4q_cf_s0_test'])),
    ('GRPO vs replay-only continuation and the recipe, fresh external', significance_table(RESULTS, 'v4q_grpo_s0_ext2', ['v4q_sftc_s0_ext2', 'v4q_cf_s0_ext2'])),
    ('Held-out tool TELEA', significance_table(RESULTS, 'v4q_inp_telea_grpo_s0_test', ['v4q_inp_telea_sftc_s0_test', 'v4q_inp_telea_cf_s0_test'])),
    ('Held-out tool diffusion', significance_table(RESULTS, 'v4q_inp_diffusion_grpo_s0_test', ['v4q_inp_diffusion_sftc_s0_test', 'v4q_inp_diffusion_cf_s0_test'])),
    ('Training log (GRPO)', read_text(f'{ADAPTERS}/v4q_grpo_s0/train_log.jsonl')),
""")]
        cells.append(code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""))
        return cells
    return build


def nb39c_check() -> list[dict]:
    """Notebook 39c: is the vision-adapter arm's collapse at test time real, or a save/load fault?"""
    return [md("""
# MedScope 39c: check of the vision-adapter arm (`v4q_r64v_s0`)

In pilot 39a the arm with adapters on the vision encoder trained normally (final training loss about 0.22, the same
as the frozen-vision arm) but at test time answered from the question alone (ESG 0.000 on every set: "tumor" always
yes, "polyp" always no). A model that ignores the image cannot reach that training loss, so the saved adapter may
not be what the test code loads. This notebook checks three things:

1. how many vision-encoder adapter tensors are in the saved file, and whether they are non-zero;
2. how many of them the test code's loader attaches to the model, and whether the loaded values equal the saved ones;
3. the loss of the loaded model on 200 training views (it should be near 0.22; near 0.5 or above means the loaded
   model is not the trained one).

**Needs:** any GPU, about 10 minutes. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(f"""
import torch, numpy as np, json
from safetensors.torch import load_file
from medscope.train.hf_policy import HFPolicy, VISION_MODULES
from medscope.eval.runner import load_views
from medscope.train.sft import samples_for
report = []
for name in ('v4q_r64v_s0', 'v4q_r64_s0'):
    path = f'{{ADAPTERS}}/{{name}}/final'
    saved = load_file(f'{{path}}/adapter_model.safetensors')
    vis = {{k: v for k, v in saved.items() if any(m in k for m in VISION_MODULES)}}
    nonzero = sum(1 for v in vis.values() if float(v.float().abs().max()) > 0)
    cfg = json.load(open(f'{{path}}/adapter_config.json'))
    report.append(f'{{name}}: saved tensors {{len(saved)}}, of which vision {{len(vis)}} (non-zero {{nonzero}}); '
                  f'r={{cfg.get("r")}}, target_modules={{str(cfg.get("target_modules"))[:120]}}, exclude_modules={{cfg.get("exclude_modules")}}')
    policy = HFPolicy('{BASE}', adapter=path)                      # exactly how scripts/evaluate.py loads it
    loaded = {{n: p for n, p in policy.model.named_parameters() if 'lora_' in n}}
    lvis = {{n: p for n, p in loaded.items() if any(m in n for m in VISION_MODULES)}}
    lnz = sum(1 for p in lvis.values() if float(p.float().abs().max()) > 0)
    report.append(f'{{name}}: loaded LoRA tensors {{len(loaded)}}, of which vision {{len(lvis)}} (non-zero {{lnz}})')
    # do loaded values equal saved ones? (key names differ by the adapter name PEFT inserts)
    def norm(k): return k.replace('.default', '').replace('base_model.model.', '')
    smap = {{norm(k): v for k, v in saved.items()}}
    same = diff = missing = 0
    for n, p in loaded.items():
        k = norm(n)
        if k not in smap: missing += 1
        elif torch.allclose(p.detach().float().cpu(), smap[k].float(), atol=1e-3): same += 1
        else: diff += 1
    report.append(f'{{name}}: loaded vs saved: equal {{same}}, different {{diff}}, not in file {{missing}}')
    views = [v for f in TRAIN_V4.split() for v in load_views(f)]
    rng = np.random.default_rng(0)
    losses = []
    with torch.no_grad():
        for i in rng.permutation(len(views))[:200]:
            for smp in samples_for(views[int(i)], 'agentic', 0, int(i), window_prob=0.3, small_zoom=True):
                losses.append(float(-policy.token_logprobs(smp.messages, policy.target_ids(smp.target)).mean()))
    report.append(f'{{name}}: loss of the loaded model on 200 training views: {{np.mean(losses):.3f}} (training ended near 0.22)')
    del policy; torch.cuda.empty_cache()
print('\\n'.join(report))
open(f'{{RESULTS}}/pilot_v9_lead2_check.md', 'w').write('# Check of the vision-adapter arm\\n\\n' + '\\n'.join('- ' + r for r in report) + '\\n')
"""),
    ]


def nb40_mas() -> list[dict]:
    """Notebook 40: lead 4, the counterfactual multi-agent reader (docs/PREREGISTRATION_v10.md), end to end."""
    c = nb25_v4_recipe()
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 40: lead 4 pilot, a counterfactual multi-agent reader

Pre-registered in `docs/PREREGISTRATION_v10.md` (committed before anything here ran). Five agents on every case:

1. **Direct reader**: the recipe model answers the question as asked.
2. **Question-blind reader**: the recipe model is asked only "Is there any abnormality in this image?".
3. **Specialist**: a lesion segmenter trained here on unedited training images only.
4. **Verifier**: erases the region the others point to, makes an equal edit elsewhere, and asks the direct reader again.
5. **Deciding agent**: trained here to read the image, the question and the four reports, and give the final answer.

Then the full system and five ablations (each agent removed in turn, the verifier without its control edit, and the
deciding agent alone) are tested, and the pre-registered rule is applied. A pilot: one seed, a go signal leads to a
confirmatory plan, nothing more.

**Needs:** an A100 (about 12 hours in all) or a G4 / 80 GB GPU (about 6-8 hours: test sets run three at a time).
Run all; nothing to set. Every stage resumes where it stopped, so if the session ends, run all again.
The first minutes run a small end-to-end smoke test of every step on 8 views, so a code fault shows up before the
long stages start.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7],
        code(LAMA_CELL),
        code(r"""
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PREREGISTRATION_v10.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PREREGISTRATION_v10.md is not in the repository: do not train without the pre-registration'
print('pre-registration committed:', plan)
"""),
        code(B(r"""
import json, shutil
from concurrent.futures import ThreadPoolExecutor
RECIPE = f'{ADAPTERS}/v4_s1/final'
assert os.path.exists(f'{RECIPE}/adapter_config.json'), f'the stage-1 recipe adapter is missing: {RECIPE}'
SPEC, REPORTS, MAS = f'{ADAPTERS}/specialist_v10', f'{RESULTS}/mas_reports', f'{ADAPTERS}/v4q_mas_s0'
os.makedirs(REPORTS, exist_ok=True)
BIG = GPU_GB >= 70
RB = 16 if BIG else 12          # views per reports batch (each runs two readers, then the verifier's two questions);
                                # 16 leaves room for three processes on one 80 GB GPU (24 ran out of memory)
PAR = 3 if BIG else 1           # independent test sets at a time on one GPU
TRAIN = f'{TRAIN_V4_BASE} {TRAIN_NEG_V4}'
VOCAB = f'--vocab-from {TEST_VIEWS} {TEST_NEG}'
SETS = {'test': (f'{TEST_VIEWS} {TEST_NEG}', ''), 'ext': (EXT_VIEWS, ''), 'ext2': (EXT2, ''),
        'telea': (f'{INP}/telea/views.jsonl', VOCAB), 'diffusion': (f'{INP}/diffusion/views.jsonl', VOCAB)}
TAG = {'full': 'mas', 'nob': 'masnob', 'nos': 'masnos', 'nov': 'masnov', 'noc': 'masnoc', 'dir': 'masdir'}
def run_name(tag, s):
    return f'v4q_inp_{s}_{tag}_s0_test' if s in ('telea', 'diffusion') else f'v4q_{tag}_s0_{s}'
def run_par(cmds):
    if PAR == 1 or len(cmds) == 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
print(f'GPU {round(GPU_GB)} GB | reports batch {RB} | test sets at a time {PAR}')
""")),
        md("## 1. The specialist: lesion segmenter on unedited training images (about 30-60 minutes)"),
        code(r"""
meta = f'{SPEC}/specialist.json'
if not (os.path.exists(meta) and json.load(open(meta)).get('finished')):
    sh(f'python scripts/train_specialist.py --views {TRAIN_V4_BASE} --negatives {TRAIN_NEG_V4} --out {SPEC} --workers {min(8, os.cpu_count() or 4)}')
print(open(meta).read())
"""),
        md("## 2. Smoke test of every later step on 8 training views (a few minutes; nothing kept)"),
        code(B(r"""
SMOKE = '/content/work/mas_smoke'
if not os.path.exists(f'{MAS}/final/adapter_config.json'):
    shutil.rmtree(SMOKE, ignore_errors=True)
    sh(f'python scripts/mas_reports.py --model @BASE@ --adapter {RECIPE} --specialist {SPEC} --views {TRAIN} --subsample 8 --out {SMOKE}/reports.jsonl --batch-size 4')
    print(open(f'{SMOKE}/reports.jsonl').readline()[:1500])
    sh(f'python scripts/train_arbiter.py --model @BASE@ --init {RECIPE} --views {TRAIN} --reports {SMOKE}/reports.jsonl --out {SMOKE}/arbiter --grad-accum 2 --max-steps 2')
    sh(f'python scripts/eval_mas.py --model @BASE@ --arbiter {SMOKE}/arbiter/final --views {TRAIN} --reports {SMOKE}/reports.jsonl --only-with-reports --out {SMOKE}/eval --name smoke --batch-size 4')
    print('smoke test passed')
else:
    print('the deciding agent is already trained: smoke test skipped')
""")),
        md("## 3. Reports of the other agents on 4,000 training views (about 2 hours on an A100)"),
        code(B(r"""
if not os.path.exists(f'{MAS}/final/adapter_config.json'):
    sh(f'python scripts/mas_reports.py --model @BASE@ --adapter {RECIPE} --specialist {SPEC} --views {TRAIN} --subsample 4000 --out {REPORTS}/train.jsonl --batch-size {RB}')
print(sum(1 for _ in open(f'{REPORTS}/train.jsonl')), 'training views with reports')
""")),
        md("## 4. Train the deciding agent (about 2 hours on an A100)"),
        code(B(r"""
if not os.path.exists(f'{MAS}/final/adapter_config.json'):
    sh(f'python scripts/train_arbiter.py --model @BASE@ --init {RECIPE} --views {TRAIN} --reports {REPORTS}/train.jsonl --out {MAS}')
print(open(f'{MAS}/state.json').read())
""")),
        md("## 5. Reports on every test set (about 3-4 hours on an A100; three sets at a time on an 80 GB GPU)"),
        code(B(r"""
run_par([f'python scripts/mas_reports.py --model @BASE@ --adapter {RECIPE} --specialist {SPEC} --views {v} {x} --out {REPORTS}/{s}.jsonl --batch-size {RB}'
         for s, (v, x) in SETS.items()])
""")),
        md("## 6. Test the full system everywhere, and the five ablations on the fresh external set and the held-out tools"),
        code(B(r"""
jobs = [('full', s) for s in SETS] + [(a, s) for a in ('nob', 'nos', 'nov', 'noc', 'dir') for s in ('ext2', 'telea', 'diffusion')]
run_par([f'python scripts/eval_mas.py --model @BASE@ --arbiter {MAS}/final --ablation {a} --views {SETS[s][0]} {SETS[s][1]} '
         f'--reports {REPORTS}/{s}.jsonl --out {RESULTS}/{run_name(TAG[a], s)} --name v4q_{TAG[a]}_s0 '
         f'--split {"test" if s in ("telea", "diffusion") else s} --batch-size {BATCH}' for a, s in jobs])
""")),
        md("## 7. The pre-registered rule"),
        code(r"""
!python scripts/v10_rule.py --results {RESULTS} --out {RESULTS}/v10_rule.md
"""),
        publish("MedScope report - 40 pilot: counterfactual multi-agent reader", """
    ('Pre-registered rule, ablations and the agents on their own', read_text(f'{RESULTS}/v10_rule.md')),
    ('Full system vs replay-only continuation and the recipe, main test', significance_table(RESULTS, 'v4q_mas_s0_test', ['v4q_sftc_s0_test', 'v4q_cf_s0_test'])),
    ('Full system vs replay-only continuation and the recipe, fresh external', significance_table(RESULTS, 'v4q_mas_s0_ext2', ['v4q_sftc_s0_ext2', 'v4q_cf_s0_ext2'])),
    ('Full system vs the recipe, external centres', significance_table(RESULTS, 'v4q_mas_s0_ext', ['v4q_cf_s0_ext'])),
    ('Held-out tool TELEA', significance_table(RESULTS, 'v4q_inp_telea_mas_s0_test', ['v4q_inp_telea_sftc_s0_test', 'v4q_inp_telea_cf_s0_test'])),
    ('Held-out tool diffusion', significance_table(RESULTS, 'v4q_inp_diffusion_mas_s0_test', ['v4q_inp_diffusion_sftc_s0_test', 'v4q_inp_diffusion_cf_s0_test'])),
    ('Specialist', read_text(f'{ADAPTERS}/specialist_v10/specialist.json')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb41_mas2() -> list[dict]:
    """Notebook 41: the one declared retry of lead 4 (docs/PREREGISTRATION_v11.md): the deciding agent learns from
    reports made on images no agent has seen in training (the validation set)."""
    c = nb25_v4_recipe()
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 41: lead 4 retry, the deciding agent learns from unseen images

The first run (notebook 40) helped on the held-out tests but missed far too many real lesions at new hospitals. Its
deciding agent had learned from the other agents' answers on images they were trained on, where they are almost
always right, so it trusted "nothing found" too much. Here it learns from their answers on the **validation images,
which no agent has seen**, so it learns how far to trust them. Everything else is as in notebook 40, and the same
pre-registered rule decides (`docs/PREREGISTRATION_v11.md`, committed before this ran). This is the only retry.

**Needs:** notebook 40 finished (it reuses its segmenter and its test-set reports). An 80 GB GPU: about 3-4 hours
(validation reports in three parallel parts); a 40 GB A100: about 5-6 hours. Run all; nothing to set. Every stage
resumes if the session ends.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL), c[7],
        code(LAMA_CELL),
        code(r"""
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/PREREGISTRATION_v11.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/PREREGISTRATION_v11.md is not in the repository: do not train without the pre-registration'
print('pre-registration committed:', plan)
"""),
        code(B(r"""
import json, shutil, glob
from concurrent.futures import ThreadPoolExecutor
RECIPE = f'{ADAPTERS}/v4_s1/final'
SPEC, REPORTS, MAS2 = f'{ADAPTERS}/specialist_v10', f'{RESULTS}/mas_reports', f'{ADAPTERS}/v4q_mas2_s0'
assert os.path.exists(f'{RECIPE}/adapter_config.json'), 'the recipe adapter is missing'
assert json.load(open(f'{SPEC}/specialist.json')).get('finished'), 'run notebook 40 first: its segmenter is reused'
BIG = GPU_GB >= 70
RB, PAR = (16, 3) if BIG else (12, 1)
VAL = f'{VAL_V4} {VAL_NEG_V4}'
VOCAB = f'--vocab-from {TEST_VIEWS} {TEST_NEG}'
SETS = {'test': (f'{TEST_VIEWS} {TEST_NEG}', ''), 'ext': (EXT_VIEWS, ''), 'ext2': (EXT2, ''),
        'telea': (f'{INP}/telea/views.jsonl', VOCAB), 'diffusion': (f'{INP}/diffusion/views.jsonl', VOCAB)}
def run_name(tag, s):
    return f'v4q_inp_{s}_{tag}_s0_test' if s in ('telea', 'diffusion') else f'v4q_{tag}_s0_{s}'
def run_par(cmds):
    if PAR == 1 or len(cmds) == 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
print(f'GPU {round(GPU_GB)} GB | reports batch {RB} | parallel parts {PAR}')
""")),
        md("## 1. Reports of the other agents on every validation view (images no agent was trained on)"),
        code(B(r"""
if not os.path.exists(f'{MAS2}/final/adapter_config.json'):
    run_par([f'python scripts/mas_reports.py --model @BASE@ --adapter {RECIPE} --specialist {SPEC} --views {VAL} --shard {k}/{PAR} --out {REPORTS}/val_{k}of{PAR}.jsonl --batch-size {RB}'
             for k in range(PAR)])
VAL_REPORTS = ' '.join(sorted(glob.glob(f'{REPORTS}/val_*of{PAR}.jsonl')))
print(VAL_REPORTS, '|', sum(sum(1 for _ in open(f)) for f in VAL_REPORTS.split()), 'validation views with reports')
""")),
        md("## 2. Train the deciding agent on them (3 epochs)"),
        code(B(r"""
if not os.path.exists(f'{MAS2}/final/adapter_config.json'):
    sh(f'python scripts/train_arbiter.py --model @BASE@ --init {RECIPE} --views {VAL} --reports {VAL_REPORTS} --epochs 3 --out {MAS2}')
print(open(f'{MAS2}/state.json').read())
""")),
        md("## 3. Test-set reports (reused from notebook 40; anything missing is computed)"),
        code(B(r"""
run_par([f'python scripts/mas_reports.py --model @BASE@ --adapter {RECIPE} --specialist {SPEC} --views {v} {x} --out {REPORTS}/{s}.jsonl --batch-size {RB}'
         for s, (v, x) in SETS.items()])
""")),
        md("## 4. Test the full system everywhere and the five ablations on the fresh external set and the held-out tools"),
        code(B(r"""
jobs = [('full', s) for s in SETS] + [(a, s) for a in ('nob', 'nos', 'nov', 'noc', 'dir') for s in ('ext2', 'telea', 'diffusion')]
tag = lambda a: 'mas2' + ('' if a == 'full' else a)
run_par([f'python scripts/eval_mas.py --model @BASE@ --arbiter {MAS2}/final --ablation {a} --views {SETS[s][0]} {SETS[s][1]} '
         f'--reports {REPORTS}/{s}.jsonl --out {RESULTS}/{run_name(tag(a), s)} --name v4q_{tag(a)}_s0 '
         f'--split {"test" if s in ("telea", "diffusion") else s} --batch-size {BATCH}' for a, s in jobs])
""")),
        md("## 5. The pre-registered rule"),
        code(r"""
!python scripts/v10_rule.py --results {RESULTS} --base mas2 --out {RESULTS}/v11_rule.md
"""),
        publish("MedScope report - 41 pilot: multi-agent reader, out-of-sample reports", """
    ('Pre-registered rule and ablations', read_text(f'{RESULTS}/v11_rule.md')),
    ('Retry vs first run, replay-only continuation and the recipe, fresh external', significance_table(RESULTS, 'v4q_mas2_s0_ext2', ['v4q_mas_s0_ext2', 'v4q_sftc_s0_ext2', 'v4q_cf_s0_ext2'])),
    ('Retry vs first run and the recipe, external centres', significance_table(RESULTS, 'v4q_mas2_s0_ext', ['v4q_mas_s0_ext', 'v4q_cf_s0_ext'])),
    ('Retry vs first run, replay-only continuation and the recipe, main test', significance_table(RESULTS, 'v4q_mas2_s0_test', ['v4q_mas_s0_test', 'v4q_sftc_s0_test', 'v4q_cf_s0_test'])),
    ('Held-out tool TELEA', significance_table(RESULTS, 'v4q_inp_telea_mas2_s0_test', ['v4q_inp_telea_mas_s0_test', 'v4q_inp_telea_sftc_s0_test', 'v4q_inp_telea_cf_s0_test'])),
    ('Held-out tool diffusion', significance_table(RESULTS, 'v4q_inp_diffusion_mas2_s0_test', ['v4q_inp_diffusion_mas_s0_test', 'v4q_inp_diffusion_sftc_s0_test', 'v4q_inp_diffusion_cf_s0_test'])),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb42a_screen() -> list[dict]:
    """Notebook 42a: screening stage A (docs/SCREENING.md), CPU only."""
    return [md("""
# MedScope 42a: screening stage A, about 130 ideas in minutes (CPU only)

Every idea here decides, per image, whether to keep the recipe model's answer, say the finding is absent, refer, or
say it is present, using only the answers the other agents already gave in notebooks 40-41 (question-blind reader,
lesion segmenter, verifier). No model is run. Ideas are tried on the **validation images only**: picked on one half,
checked on the other. The test sets are not touched. The pass rule was written in `docs/SCREENING.md` before this
ran; it asks for a better evidence sensitivity gap, not just a different yes/no threshold.

**Needs:** notebooks 40 and 41 finished. A CPU runtime is enough, about 10-15 minutes. Run all; nothing to set.
"""),
        code(SETUP), code(RESTORE_ALL), code(RESTORE_V4),
        code(r"""
import glob
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/SCREENING.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/SCREENING.md is not in the repository'
print('screening plan committed:', plan)
VAL_REPORTS = ' '.join(sorted(glob.glob(f'{RESULTS}/mas_reports/val_*of*.jsonl')))
assert VAL_REPORTS, 'no validation reports: run notebook 41 first'
print(VAL_REPORTS)
sh(f'python scripts/screen_a.py --views {VAL_V4} {VAL_NEG_V4} --reports {VAL_REPORTS} --out {RESULTS}/screen_a')
"""),
        publish("MedScope report - 42a screening stage A", """
    ('Stage A', read_text(f'{RESULTS}/screen_a/screen_a.md')),
"""),
    ]


def nb42b_screen() -> list[dict]:
    """Notebook 42b: screening stage B (docs/SCREENING.md): new image evidence on a validation dev set."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 42b: screening stage B, new evidence from the images

Stage A showed that combining the answers we already had cannot separate an erased lesion from a real one any better.
Here each validation image gets **new** evidence: the recipe's answer on altered copies (mirror, crop, contrast), on a
close-up of the region it marked (and an equal close-up elsewhere), under a cautious prompt, its own probability of
"present", a second model's answer (Qwen2.5-VL-7B), and the segmenter's score. Then about 100 ideas that use this
evidence are screened with the stage-A rule, which now has to hold on our own erasures **and** on erasures made with
TELEA, a tool none of our models was trained or tested with during screening. Validation images only; the test sets
are not touched.

**Needs:** notebooks 40 and 41 finished (the segmenter). An A100 (or L4) GPU: about 1.5-2 hours on an A100 80 GB,
2.5-3 hours on 40 GB; the notebook stops at once on a T4, which would take 8+ hours. Run all; nothing to set. If the session ends, run all again: it continues where it stopped.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/SCREENING.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/SCREENING.md is not in the repository'
print('screening plan, latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
ALLOW_SMALL_GPU = False      # a T4 (15 GB) works but takes 8+ hours: set True only if nothing better is available
if GPU_GB < 20 and not ALLOW_SMALL_GPU:
    raise SystemExit('This GPU is too small for a fast run (T4 or none). Runtime > Change runtime type > A100 (or L4), '
                     'then run all again. Everything already computed is kept.')
SB = f'{RESULTS}/screen_b'
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --probes {SB}/probes.jsonl '
        f'--out {SB} --model @BASE@ --adapter {ADAPTERS}/v4_s1/final --second-model Qwen/Qwen2.5-VL-7B-Instruct '
        f'--specialist {ADAPTERS}/specialist_v10 --batch-size {12 if GPU_GB >= 70 else 6 if GPU_GB >= 35 else 3}')
print('GPU', round(GPU_GB), 'GB')
""")),
        md("## 1. New evidence on every dev image (the long part)"),
        code(r"""
sh(f'python scripts/screen_b.py {ARGS} --stage probe')
"""),
        md("## 2. Screen the ideas (CPU, a few minutes)"),
        code(r"""
sh(f'python scripts/screen_b.py {ARGS} --stage screen')
"""),
        publish("MedScope report - 42b screening stage B", """
    ('Stage B', read_text(f'{RESULTS}/screen_b/screen_b.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb44_fw_stage0() -> list[dict]:
    """Notebook 44: framework stage 0 (docs/FRAMEWORK_STAGE0.md): site-matched edits, scores and probes (validation)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 44: framework stage 0 - does the model answer from the lesion or from where the image was edited?

Our erasures are always edited **at** the lesion and our control edits **elsewhere**, so a model could learn
"edited where the question points -> absent" instead of looking for the lesion. This notebook adds edits made **at
the same place with the lesion left intact** (a ring around it), the erasure with the lesion put back, and half
erasures, and scores six models on them, plus linear probes on the recipe's internal features. No training. The
reading rule was fixed in `docs/FRAMEWORK_STAGE0.md` before this ran; it decides which framework is built.
Validation images only; the test sets are not touched.

**Needs:** notebook 42b finished (its dev set and answers are reused). An A100 (or L4/G4) GPU, about 1 hour; the
notebook stops at once on a T4. Run all; nothing to set. If the session ends, run all again: it continues.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(LAMA_CELL),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/FRAMEWORK_STAGE0.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/FRAMEWORK_STAGE0.md is not in the repository'
print('stage 0 plan, latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
SB = f'{RESULTS}/screen_b'
assert os.path.exists(f'{SB}/probes.jsonl'), 'run notebook 42b first (its answers check the score)'
S0 = f'{RESULTS}/fw_stage0'
MODELS = [('recipe', f'{ADAPTERS}/v4_s1/final'), ('base', ''), ('nocf', f'{ADAPTERS}/v4q_nocf_s0/final'),
          ('erasures_only', f'{ADAPTERS}/v4q_tgt_s0/final'), ('cmcc', f'{ADAPTERS}/v4q_cmccn_s0/final'),
          ('replay_control', f'{ADAPTERS}/v4q_sftc_s0/final')]
for n, a in MODELS:
    print(f'{n:15s}', a or '(no adapter)', '' if not a or os.path.exists(a) else '<- MISSING, will be skipped')
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
        f'--base-model @BASE@ --probes {SB}/probes.jsonl --hidden-dir {WORK}/fw_stage0_hidden '
        + ' '.join(f'--model {n}={a}' for n, a in MODELS))
""")),
        md("## 1. The new views (LaMa and TELEA; a few minutes)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage views')
"""),
        md("## 2. Scores of the six models, one at a time (the long part, about 45 minutes on an A100)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage score')
"""),
        md("## 3. The reading (CPU, a minute)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage analyse')
"""),
        publish("MedScope report - 44 framework stage 0", """
    ('Stage 0', read_text(f'{RESULTS}/fw_stage0/stage0.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb44b_fw_stage0_gen() -> list[dict]:
    """Notebook 44b: stage 0 rerun with the agent's generated answers (docs/FRAMEWORK_STAGE0.md, amendment)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 44b: framework stage 0 rerun with the model's real answers

Notebook 44's quick score failed its own pre-registered check (the "present" reply was penalised for its length,
my design error), so, as the plan says, stage 0 is decided on the agent's **generated answers**: the recipe and the
untrained base model answer every view (same-site ring edits, restored and half erasures, the LaMa and TELEA
erasures and controls), then CMCC for comparison. Validation images only.

**Needs:** notebook 44 finished (its views are reused). An A100 (or L4/G4), about 1.5 hours (the last model, CMCC,
is only descriptive: you can stop after the recipe and base and still run the last two cells). Run all; nothing to
set. If the session ends, run all again: it continues where it stopped.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/FRAMEWORK_STAGE0.md', cwd='/content/medscope').stdout.strip().splitlines()
print('stage 0 plan (with amendment), latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
SB, S0 = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0'
assert os.path.exists(f'{S0}/views.json'), 'run notebook 44 first'
MODELS = [('recipe', f'{ADAPTERS}/v4_s1/final'), ('base', ''), ('nocf', f'{ADAPTERS}/v4q_nocf_s0/final'),
          ('erasures_only', f'{ADAPTERS}/v4q_tgt_s0/final'), ('cmcc', f'{ADAPTERS}/v4q_cmccn_s0/final'),
          ('replay_control', f'{ADAPTERS}/v4q_sftc_s0/final')]
GEN = [('recipe', f'{ADAPTERS}/v4_s1/final'), ('base', ''), ('cmcc', f'{ADAPTERS}/v4q_cmccn_s0/final')]
BS = 24 if GPU_GB >= 70 else 12 if GPU_GB >= 35 else 6
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
        f'--base-model @BASE@ --probes {SB}/probes.jsonl --batch-size {BS} '
        + ' '.join(f'--model {n}={a}' for n, a in MODELS) + ' ' + ' '.join(f'--gen-model {n}={a}' for n, a in GEN))
""")),
        md("## 1. The agent's answers on every view: recipe, base, then CMCC (the long part)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage generate')
"""),
        md("## 2. The reading (CPU, a minute)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage analyse_gen')
"""),
        publish("MedScope report - 44b framework stage 0 generated answers", """
    ('Stage 0, generated answers', read_text(f'{RESULTS}/fw_stage0/stage0_gen.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb44c_fw_stage0_base() -> list[dict]:
    """Notebook 44c: the base model's answers that stage 0 still needs (docs/FRAMEWORK_STAGE0.md, amendment)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 44c: finish stage 0 - the untrained model's answers on the views the rule needs

Notebook 44b finished the recipe but stopped the untrained base model after 270 of its views, before any
same-site ring view, so the pre-registered rule cannot be applied yet (the recipe passes its first two tests on
TELEA; the third compares it with the base model). This notebook runs the base model on exactly the views the rule
needs (unedited images, ring edits and control edits, LaMa and TELEA), continuing from the 270 already done, then
applies the rule. Validation images only.

**Needs:** notebooks 44 and 44b. An A100 (or L4/G4), about 1 hour. Run all; nothing to set. If the session ends,
run all again: it continues where it stopped. Please let it reach the end this time.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/FRAMEWORK_STAGE0.md', cwd='/content/medscope').stdout.strip().splitlines()
print('stage 0 plan (with amendment), latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
SB, S0 = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0'
assert os.path.exists(f'{S0}/views.json'), 'run notebook 44 first'
MODELS = [('recipe', f'{ADAPTERS}/v4_s1/final'), ('base', ''), ('nocf', f'{ADAPTERS}/v4q_nocf_s0/final'),
          ('erasures_only', f'{ADAPTERS}/v4q_tgt_s0/final'), ('cmcc', f'{ADAPTERS}/v4q_cmccn_s0/final'),
          ('replay_control', f'{ADAPTERS}/v4q_sftc_s0/final')]
GEN = [('recipe', f'{ADAPTERS}/v4_s1/final'), ('base', '')]
assert os.path.exists(f'{S0}/answers_recipe.jsonl'), 'run notebook 44b first (the recipe answers)'
BS = 24 if GPU_GB >= 70 else 12 if GPU_GB >= 35 else 6
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
        f'--base-model @BASE@ --probes {SB}/probes.jsonl --batch-size {BS} '
        + ' '.join(f'--model {n}={a}' for n, a in MODELS) + ' ' + ' '.join(f'--gen-model {n}={a}' for n, a in GEN))
BASE_ONLY = ARGS.replace(f"--gen-model recipe={ADAPTERS}/v4_s1/final", '') + ' --gen-variants original,ring,control'
""")),
        md("## 1. The base model's answers on the unedited, ring and control views (the long part)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {BASE_ONLY} --stage generate')
"""),
        md("## 2. The reading (CPU, a minute)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage analyse_gen')
"""),
        publish("MedScope report - 44c framework stage 0 decision", """
    ('Stage 0, generated answers', read_text(f'{RESULTS}/fw_stage0/stage0_gen.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb45_fw_stage1() -> list[dict]:
    """Notebook 45: framework stage 1 screen (docs/FRAMEWORK_STAGE1.md): tool-family training, validation only."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 45: framework stage 1 - teach the model that an editing tool is not evidence

Stage 0 found that our training made the model about twice as likely to deny a lesion it can see when an unfamiliar
tool (TELEA) has edited the image near it or elsewhere. Here two short training arms continue the recipe on the
**same 2,739 cases** as the replay-only control, but every erasure and its control edit are made with one of four
tools (LaMa, blur, mean fill, shuffled pixels), the control either elsewhere or in a ring right around the lesion, so
neither the tool nor the place of an edit tells the answer. TELEA and the diffusion tool are never used in training.
Arm 1 only replays these views; arm 2 adds the paired-view terms. Both are compared with the control on validation
images, by the rule fixed in `docs/FRAMEWORK_STAGE1.md` before training.

**Needs:** notebooks 42b and 44-44c (dev set, ring views, recipe answers). A G4 (RTX PRO 6000, 96 GB) or an A100
80 GB: about 6 hours (two jobs at a time); on 40 GB about 10 hours (one at a time). Run all; nothing to set. If the
session ends, run all again: training resumes from its checkpoints and finished answers are kept.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(LAMA_CELL),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/FRAMEWORK_STAGE1.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/FRAMEWORK_STAGE1.md is not in the repository: do not train without the pre-registration'
print('stage 1 plan committed:', plan[-1], '| latest:', plan[0])
import torch
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 35:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > A100 (or G4), then run all again.')
BIG = GPU_GB >= 70
PAR = 2 if BIG else 1
BS = 16 if BIG else 12
def run_par(cmds):
    if PAR == 1 or len(cmds) == 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
RECIPE = f'{ADAPTERS}/v4_s1/final'
CONTROL = f'{ADAPTERS}/v4q_sftc_s0/final'
for a in (RECIPE, CONTROL):
    assert os.path.exists(f'{a}/adapter_config.json'), f'missing adapter: {a}'
SB, S0, S1 = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0', f'{RESULTS}/fw_stage1'
assert os.path.exists(f'{S0}/answers_recipe.jsonl'), 'run notebooks 44, 44b and 44c first'
TF = f'{WORK}/toolfamily'
COMMON = (f'--model @BASE@ --init {RECIPE} --views {TF}/views.jsonl --negatives {TRAIN_NEG_V4} --neg-every 3 '
          f'--cases 0 --lr 2e-5 --grad-accum 8 --seed 0')
ARMS = {'tf_replay': ('v4q_tfr_s0', '--l-did 0 --l-inv 0 --l-act 0'),
        'tf_cmcc': ('v4q_tfc_s0', '--tau 2.0 --l-did 0.5 --l-inv 0.5 --l-act 0.5')}
GEN = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
       f'--base-model @BASE@ --batch-size {BS} --gen-variants original,erased,control,ring,negative')
print('GPU', round(GPU_GB), 'GB | jobs at a time', PAR, '| answer batch', BS)
""")),
        md("## 1. Tool-family views for the control's 2,739 training cases (CPU and LaMa; about 10-20 minutes)"),
        code(r"""
if not os.path.exists(f'{TF}/views.jsonl'):
    sh(f'python scripts/build_toolfamily.py --views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --cases 3000 --seed 0 --out {TF}')
print(sum(1 for _ in open(f'{TF}/views.jsonl')), 'training views')
"""),
        md("## 2. Train the two arms (resumable; about 2-2.5 hours with both at once)"),
        code(r"""
cmds = []
for arm, (name, weights) in ARMS.items():
    out = f'{ADAPTERS}/{name}'
    if not os.path.exists(f'{out}/final/adapter_config.json'):
        cmds.append(f'python scripts/train_cmcc.py {COMMON} {weights} --out {out}')
run_par(cmds)
for arm, (name, _) in ARMS.items():
    print(name, open(f'{ADAPTERS}/{name}/state.json').read()[:300])
"""),
        md("## 3. Answers of the control and both arms on the validation views (about 1.5 hours each)"),
        code(r"""
models = [('replay_control', CONTROL)] + [(arm, f'{ADAPTERS}/{name}/final') for arm, (name, _) in ARMS.items()]
run_par([f'python scripts/fw_stage0.py {GEN} --gen-model {n}={a} --stage generate' for n, a in models])
"""),
        md("## 4. The rule (CPU, a minute)"),
        code(r"""
sh(f'python scripts/fw_stage1.py --answers {S0} --control replay_control --arms tf_replay tf_cmcc --reference recipe --out {S1}')
"""),
        publish("MedScope report - 45 framework stage 1 screen", """
    ('Stage 1 screen', read_text(f'{RESULTS}/fw_stage1/stage1.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb46_paper_orchestra() -> list[dict]:
    """Notebook 46: draft the manuscript with PaperOrchestra (google-research/paper-orchestra) from the study's materials."""
    return [md("""
# MedScope 46: draft the full manuscript with PaperOrchestra

PaperOrchestra (Google Research) is a team of writing agents: outline, literature search (Google Search grounding
plus Semantic Scholar checks), section writing, refinement and figure/diagram generation, ending in a compiled LaTeX
paper. It writes the paper from two files we give it: `paper/orchestra/raw_materials/idea_sparse.md` (the research
idea and framework) and `experimental_log.md` (every result, with its caveats), plus a preprint template with your
name (`paper/orchestra/template`). Nothing in this notebook writes paper text itself.

**Needs:** a CPU runtime is enough (no GPU). Colab secrets: `GEMINI_API_KEY` (required: the agents and the figure
generator run on Gemini); optional `SEMANTIC_SCHOLAR_API_KEY` (faster, fewer failed citation checks) and
`OPENAI_API_KEY`. About 30-90 minutes, depending on the API. Output: `MyDrive/medscope/manuscript/<run>/`
(final_paper.pdf, the LaTeX folder with figures and references.bib, and a zip of it). Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP),
        code(r"""
# PaperOrchestra itself, LaTeX for compiling, and its Python packages
import os, subprocess, shutil, time
PO = '/content/paper-orchestra'
if not os.path.exists(PO):
    subprocess.run(['git', 'clone', '-q', '--depth', '1', 'https://github.com/google-research/paper-orchestra', PO], check=True)
print('PaperOrchestra:', subprocess.run(['git', '-C', PO, 'log', '--oneline', '-1'], capture_output=True, text=True).stdout.strip())
# PaperOrchestra prints the Semantic Scholar key in full; print only its last 4 characters instead
su = f'{PO}/utils/scholar_utils.py'
src = open(su).read()
src = src.replace('print(f"Using S2 API Key: {S2_API_KEY}")',
                  'print("Using S2 API Key: " + ("..." + S2_API_KEY[-4:] if S2_API_KEY else "none"))')
open(su, 'w').write(src)
assert 'Using S2 API Key: {S2_API_KEY}' not in open(su).read()
if shutil.which('pdflatex') is None:
    print('installing LaTeX (about 3-5 minutes) ...')
    subprocess.run('apt-get -qq update && apt-get -qq install -y texlive-latex-base texlive-latex-recommended '
                   'texlive-latex-extra texlive-fonts-recommended texlive-science texlive-bibtex-extra cm-super > /dev/null',
                   shell=True, check=True)
print('pdflatex:', shutil.which('pdflatex'), '| bibtex:', shutil.which('bibtex'))
reqs = [r.strip() for r in open(f'{PO}/requirements.txt') if r.strip() and r.strip() != 'streamlit']
subprocess.run(['pip', 'install', '-q', '-U', *reqs], check=True)
print('python packages installed')
"""),
        code(r"""
# API keys from Colab secrets into PaperOrchestra's .env (never printed, never written to Drive)
keys = {n: (secret(n) or '').strip() for n in ('GEMINI_API_KEY', 'SEMANTIC_SCHOLAR_API_KEY', 'OPENAI_API_KEY')}
if not keys['GEMINI_API_KEY']:
    raise SystemExit('Add the Colab secret GEMINI_API_KEY (Secrets panel, key icon) and run all again.')
with open(f'{PO}/.env', 'w') as f:
    for n, v in keys.items():
        f.write(f'{n}={v}\n')
for n, v in keys.items():
    os.environ[n] = v
    print(f'{n}:', 'set' if v else 'not set (optional)' if n != 'GEMINI_API_KEY' else 'MISSING')

# pick the writing and image models by trying them (the model list can include models this key cannot use)
import re
from google import genai
client = genai.Client(api_key=keys['GEMINI_API_KEY'])     # keep a reference while it is used
try:
    listed = [m.name.split('/')[-1] for m in client.models.list()]
except Exception as e:
    print('could not list models (' + type(e).__name__ + ')')
    listed = []
def version(n):
    m = re.search(r'gemini-(\d+(?:\.\d+)?)', n)
    return float(m.group(1)) if m else 0.0
from google.genai import types
SEARCH = types.GenerateContentConfig(tools=[types.Tool(google_search=types.GoogleSearch())])
def works(model, search=False):
    # the writer must also accept Google Search grounding (PaperOrchestra's literature agent uses it)
    try:
        client.models.generate_content(model=model, contents='Reply with the single word OK.',
                                       config=SEARCH if search else None)
        return True
    except Exception as e:
        print(f'  {model}: not usable ({str(e)[:90]})')
        return False
def first_working(candidates, search=False):
    seen = []
    for c in candidates:
        if c not in seen:
            seen.append(c)
            if works(c, search):
                return c
    return None
# current model names from https://ai.google.dev/gemini-api/docs/models (checked 15 Nov 2026):
# gemini-4-argon is the stable flagship; gemini-3-pro-preview is shut down; preview models usually need billing;
# stable image models: gemini-3-pro-image (Nano Banana Pro), gemini-nano-banana-2.1, gemini-3.1-flash-image
WRITER = first_working(['gemini-4-argon', 'gemini-3.1-pro-preview']
                       + sorted([n for n in listed if ('pro' in n or 'argon' in n) and 'image' not in n
                                 and 'tts' not in n and version(n) >= 3], key=version, reverse=True), search=True)
IMAGE = first_working(['gemini-3-pro-image', 'gemini-nano-banana-2.1', 'gemini-3.1-flash-image']
                      + sorted([n for n in listed if ('image' in n or 'banana' in n) and version(n) >= 2.5],
                               key=version, reverse=True))
print('writer / reflection / plotting model:', WRITER, '| image model:', IMAGE)
assert WRITER, 'no writing model (with Google Search) answered with this key; paste the lines above into the chat'
USE_PLOTTING = IMAGE is not None
# PaperOrchestra also hard-codes model names inside its code (e.g. gemini-3-flash-preview in the literature agent);
# replace every one with a model this key can use
FAST = first_working(['gemini-3.8-flash', 'gemini-3.6-flash'], search=True) or WRITER
import glob
swap = {'gemini-3.1-pro-preview': WRITER, 'gemini-3-flash-preview': FAST,
        'gemini-3-pro-image-preview': IMAGE or WRITER}
changed = 0
for f in glob.glob(f'{PO}/**/*.py', recursive=True):
    src = open(f).read()
    new = src
    for old_name, new_name in swap.items():
        new = new.replace(f'"{old_name}"', f'"{new_name}"').replace(f"'{old_name}'", f"'{new_name}'")
    if new != src:
        open(f, 'w').write(new)
        changed += 1
print('fast model:', FAST, '| PaperOrchestra files updated:', changed)
if not USE_PLOTTING:
    print('no image model available: figures will not be generated (the paper will have tables only)')
"""),
        code(r"""
# the study's materials and the preprint template, from the repository
MAT = '/content/medscope/paper/orchestra/raw_materials'
TPL = '/content/medscope/paper/orchestra/template'
for f in ('idea_sparse.md', 'experimental_log.md'):
    print(f, sum(1 for _ in open(f'{MAT}/{f}')), 'lines')
RUN = time.strftime('run_%Y%m%d_%H%M')
OUT = f'/content/po_out/{RUN}'
DEST = f'{DRIVE}/manuscript/{RUN}'
os.makedirs(OUT, exist_ok=True)
print('working folder:', OUT, '| will be copied to:', DEST)
"""),
        md("## Run PaperOrchestra (the long part; progress is printed as it goes)"),
        code(r"""
cmd = (f'cd {PO} && python paper_writing_cli.py --raw_materials_dir {MAT} --latex_template_dir {TPL} '
       f'--output_dir {OUT} --use_plotting {str(USE_PLOTTING).lower()} --writer_model_name {WRITER} '
       f'--reflection_model_name {WRITER} --plotting_model_name {WRITER} '
       + (f'--image_model_name {IMAGE} ' if IMAGE else '') + '--research_cutoff 2026-11')
t0 = time.time()
try:
    sh(cmd)
finally:
    # copy whatever exists to Drive, even if a step failed
    os.makedirs(DEST, exist_ok=True)
    subprocess.run(['cp', '-r', f'{OUT}/.', DEST])
    print(f'copied to {DEST} after {(time.time() - t0) / 60:.0f} min')
"""),
        code(r"""
pdf = f'{DEST}/final_paper.pdf'
print('PDF:', pdf if os.path.exists(pdf) else 'not produced (see the log above)')
if os.path.exists(f'{DEST}/latex_writeup'):
    shutil.make_archive(f'{DEST}/latex_writeup', 'zip', f'{DEST}/latex_writeup')
    print('LaTeX source zip:', f'{DEST}/latex_writeup.zip')
for f in sorted(os.listdir(DEST)):
    print(' ', f)
"""),
    ]


def nb43_reader_verified() -> list[dict]:
    """Notebook 43: the reader-verified analysis (docs/READER_VERIFIED.md), CPU only."""
    return [md("""
# MedScope 43: which models still claim erased lesions on images doctors agree are clean?

Uses the two physicians' answers on the reader-study images to decide which erasures really removed the finding,
then scores every model already run on the main test (stored replies; no model is run) on exactly those images. The
rule for reading the result was written in `docs/READER_VERIFIED.md` before this ran.

**Needs:** a CPU runtime, about 5 minutes. The readers' answer files in `MyDrive/medscope/reader/answers/`.
Run all; nothing to set.
"""),
        code(SETUP),
        code(r"""
import glob
plan = git('log', '--diff-filter=A', '--format=%H %ci', '--', 'docs/READER_VERIFIED.md', cwd='/content/medscope').stdout.strip()
assert plan, 'docs/READER_VERIFIED.md is not in the repository'
print('analysis plan committed:', plan)
RS = f'{DRIVE}/reader'
ANS = sorted(glob.glob(f'{RS}/answers/*.json'))
print(len(ANS), 'answer files:', [os.path.basename(a) for a in ANS])
assert ANS, 'put the readers answer files (reader_XX.json) in MyDrive/medscope/reader/answers/'
sh(f'python scripts/reader_verified.py --key {RS}/key_v2.json --answers {" ".join(ANS)} --results {RESULTS} --out {RESULTS}/reader_verified.md')
"""),
        publish("MedScope report - 43 reader-verified analysis", """
    ('Reader-verified analysis', read_text(f'{RESULTS}/reader_verified.md')),
"""),
    ]


def nb26_local() -> list[dict]:
    """Notebook 26 for your own computer (one NVIDIA GPU, 12 GB or more), with Jupyter instead of Colab."""
    return [
        md("""
# MedScope 26 (local GPU): SIIM pneumothorax at original resolution (post-hoc analysis)

Notebook 26 for your own computer instead of Colab. Needs an NVIDIA GPU with 12 GB or more (RTX 4070 or better),
Linux or WSL2, Python 3.10+, about 15 GB free disk, and your medscope Google Drive folder on this computer (Google
Drive for desktop, or a downloaded copy). Run the cells in order; a rerun continues where it stopped. About 2-3 hours
on an RTX 4070 (the 256-pixel control on the same GPU included).

Kaggle key: `~/.kaggle/kaggle.json` (kaggle.com -> Settings -> API -> Create New Token), or set `KAGGLE_USERNAME`
and `KAGGLE_KEY` below. `GEMINI_API_KEY` (optional, about $2) adds gemini-4-argon, run over the API while the GPU works.
"""),
        code(r"""
import os
if os.path.basename(os.getcwd()) == 'notebooks':
    os.chdir('..')                                                # run from the repository folder
DRIVE = os.path.expanduser('~/GoogleDrive/My Drive/medscope')   # your medscope Drive folder (has v4/, adapters/, results/)
WORK = os.path.expanduser('~/medscope_work')                     # local scratch (about 15 GB)
# os.environ['KAGGLE_USERNAME'] = '...'; os.environ['KAGGLE_KEY'] = '...'
# os.environ['GEMINI_API_KEY'] = '...'
assert os.path.isdir(f'{DRIVE}/adapters') and os.path.exists(f'{DRIVE}/v4/v4.tar'), 'DRIVE must be the medscope folder'
"""),
        code(r"""
import subprocess, sys
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-e', '.[train]', 'pydicom', 'kaggle', 'pyarrow',
                'huggingface_hub', 'flash-linear-attention'], check=True)
import torch
print(torch.__version__, torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'NO CUDA GPU')
"""),
        code(r"""
import subprocess, sys
p = subprocess.Popen([sys.executable, 'scripts/siim_fullres_local.py', '--drive', DRIVE, '--work', WORK],
                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
for line in p.stdout:
    print(line, end='')
assert p.wait() == 0, 'failed: see the output above; rerunning this cell continues where it stopped'
"""),
        code(r"""
print(open(f'{DRIVE}/results/26_siim_full_resolution_report.md').read())
"""),
    ]


def nb47_review_measure() -> list[dict]:
    """Notebook 47: review measurements R3 (frozen encoders compared) and R4 (abstention ceiling measured)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    return [md("""
# MedScope 47: review measurements - is the limit this encoder, and how close are the answers to the ceiling?

Two measurements asked for by the external review, fixed in `docs/REVIEW_EXPERIMENTS.md` before this ran. No
training, no model selection, nothing tuned on a test set.

- **R4, the abstention ceiling measured.** The recipe's and the base model's hidden states on the stage-0 validation
  views are recomputed, and an out-of-sample linear probe gives a lower bound on the total-variation distance between
  erased and ring-edited (and control-edited) views. It is compared with the model's own denial gap.
- **R3, frozen encoders compared.** The same linear probe on four frozen image encoders (Qwen3.5-4B's own,
  BiomedCLIP, RAD-DINO, DINOv2): can any of them tell an erasure from a control edit better, on the main-test views
  made with LaMa and with the held-out tools?

**Needs:** notebooks 44-44c (stage-0 views and answers) and the held-out-tool test views in
`MyDrive/medscope/inpaint_test`. An A100 (or L4/G4), about 2 hours. Run all; nothing to set. If the session ends,
run all again: finished parts are kept.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/REVIEW_EXPERIMENTS.md is not in the repository: do not run without the pre-registration'
print('review plan committed:', plan[-1], '| latest:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
SB, S0 = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0'
assert os.path.exists(f'{S0}/views.json') and os.path.exists(f'{S0}/answers_recipe.jsonl'), 'run notebooks 44, 44b and 44c first'
INP = f'{DRIVE}/inpaint_test'
TOOLS = ' '.join(f'--tool {t}={INP}/{t}/views.jsonl' for t in ('telea', 'diffusion') if os.path.exists(f'{INP}/{t}/views.jsonl'))
print('held-out tools:', TOOLS or 'none found')
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
        f'--base-model @BASE@ --hidden-dir {WORK}/fw_stage0_hidden --model recipe={ADAPTERS}/v4_s1/final --model base= '
        f'--gen-model recipe={ADAPTERS}/v4_s1/final --gen-model base=')
""")),
        md("## 1. R4: hidden states of the recipe and the base model (scores are kept; about 30-40 minutes)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage score')
"""),
        md("## 2. R4: the lower bound on TV against the denial gap (CPU, a few minutes)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage tvbound')
"""),
        md("## 3. R3: four frozen encoders, whole image and lesion crop (about 1 hour)"),
        code(r"""
!pip install -q open_clip_torch
sh(f'python scripts/encoder_compare.py --train {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --test {TEST_VIEWS} {TOOLS} '
   f'--encoders qwen biomedclip raddino dinov2 --per-kind 600 --out {RESULTS}/encoder_compare')
"""),
        publish("MedScope report - 47 review measurements", """
    ('R4: the abstention ceiling, measured', read_text(f'{RESULTS}/fw_stage0/tvbound.md')),
    ('R3: frozen encoders compared', read_text(f'{RESULTS}/encoder_compare/encoders.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb48_review_arms() -> list[dict]:
    """Notebook 48: review experiments R1 (CORAL-style hard-negative swaps) and R2 (vision adapters, layer-wise decay)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    s1 = S1_ARGS
    return [md("""
# MedScope 48: review experiments - a CORAL-style comparator and a gently adapted vision encoder

Two training arms asked for by the external review, fixed in `docs/REVIEW_EXPERIMENTS.md` before training, both
screened on validation images only (the test sets are not touched):

- **R1 `v4q_hns_s0`:** the replay-only control (`v4q_sftc_s0`) plus one CORAL-style term: the answer must change
  when the image is swapped for the most similar lesion-free image of another patient (CLIP retrieval). CORAL's own
  weights are not public, so its training signal is tested inside this pipeline. Compared with the control.
- **R2 `v4_vlrd_s0`:** the stage-1 recipe with LoRA on the vision encoder too, at a tenth of the learning rate at
  the top and 0.9 times less per block below (layer-wise decay). Compared with the frozen-encoder recipe `v4_s1`:
  does it find more real lesions without losing discrimination?

**Needs:** notebooks 42b and 44-45 (dev set, stage-0 views, the control's and the recipe's answers). A G4 (RTX PRO
6000, 96 GB) or A100 80 GB: about 7-8 hours with the two trainings at once; on 40 GB about 12 hours. Run all; nothing
to set. If the session ends, run all again: training resumes from its checkpoints and finished answers are kept.

**Check in the first minutes:** R2's log must show `vision adapted: True` and several learning-rate groups.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/REVIEW_EXPERIMENTS.md is not in the repository: do not train without the pre-registration'
print('review plan committed:', plan[-1], '| latest:', plan[0])
import torch
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 35:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > A100 (or G4), then run all again.')
PAR = 2 if GPU_GB >= 70 else 1
BS = 16 if GPU_GB >= 70 else 12
def run_par(cmds):
    if PAR == 1 or len(cmds) == 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
RECIPE = f'{ADAPTERS}/v4_s1/final'
assert os.path.exists(f'{RECIPE}/adapter_config.json'), 'missing the stage-1 recipe adapter'
SB, S0, SR = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0', f'{RESULTS}/fw_review'
for need in ('answers_recipe.jsonl', 'answers_replay_control.jsonl'):
    assert os.path.exists(f'{S0}/{need}'), f'{need} missing: run notebooks 44b and 45 first'
HN = f'{DRIVE}/review/hardneg.jsonl'
R1 = (f'python scripts/train_cmcc.py --model @BASE@ --init {RECIPE} --views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl '
      f'--negatives {TRAIN_NEG_V4} --neg-every 3 --cases 3000 --lr 2e-5 --grad-accum 8 --seed 0 '
      f'--l-did 0 --l-inv 0 --l-act 0 --tau 2.0 --hard-negatives {HN} --l-swap 0.5 --out {ADAPTERS}/v4q_hns_s0')
S1 = f'@S1@'
R2 = (f'python scripts/train_sft.py --model @BASE@ {S1} --lora-vision --vision-lr-scale 0.1 --vision-layer-decay 0.9 '
      f'--seed 0 --out {ADAPTERS}/v4_vlrd_s0')
GEN = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
       f'--base-model @BASE@ --batch-size {BS} --gen-variants original,erased,control,ring,negative')
print('GPU', round(GPU_GB), 'GB | jobs at a time', PAR)
""").replace('@S1@', s1)),
        md("## 1. R1's hard negatives: CLIP retrieval over the training images (about 10-15 minutes)"),
        code(r"""
os.makedirs(os.path.dirname(HN), exist_ok=True)
if not os.path.exists(HN):
    sh(f'python scripts/build_hardneg.py --views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl --negatives {TRAIN_NEG_V4} --out {HN}')
print(open(HN.replace('.jsonl', '.md')).read())
"""),
        md("## 2. Train both arms (resumable)"),
        code(r"""
cmds = [c for c, out in ((R1, 'v4q_hns_s0'), (R2, 'v4_vlrd_s0')) if not os.path.exists(f'{ADAPTERS}/{out}/final/adapter_config.json')]
run_par(cmds)
for name in ('v4q_hns_s0', 'v4_vlrd_s0'):
    print(name, open(f'{ADAPTERS}/{name}/state.json').read()[:300])
"""),
        md("## 3. Answers of both arms on the validation views (about 1.5 hours each)"),
        code(r"""
models = [('hardneg', f'{ADAPTERS}/v4q_hns_s0/final'), ('vision_lrd', f'{ADAPTERS}/v4_vlrd_s0/final')]
run_par([f'python scripts/fw_stage0.py {GEN} --gen-model {n}={a} --stage generate' for n, a in models])
"""),
        md("## 4. The rules (CPU, a minute)"),
        code(r"""
sh(f'python scripts/fw_review.py --answers {S0} --out {SR}')
"""),
        publish("MedScope report - 48 review experiments", """
    ('R1 and R2', read_text(f'{RESULTS}/fw_review/review_experiments.md')),
    ('Hard negatives', read_text(f'{DRIVE}/review/hardneg.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb49_expert_readers() -> list[dict]:
    """Notebook 49: expert reader study (pack 4, R5): build the pack, set up automatic saving to a Google Sheet,
    publish personal reader links, follow progress, score."""
    return [md("""
# MedScope 49: expert reader study (pack 4)

Design fixed in `docs/REVIEW_EXPERIMENTS.md` (R5; delivery in Amendment 2) before any image was drawn: from the main
test set, each image from a different case, stratified by source, 36 each of unedited lesion images, LaMa erasures,
LaMa control edits, unedited lesion-free images, Stable Diffusion erasures and Stable Diffusion control edits (216
images, about 2 hours per reader, in as many sittings as they like; 212 were available, see below).

**Readers only open a personal link and answer.** Every answer is saved automatically to a Google Sheet in your Drive
as they go; nothing has to be sent back. A reader can stop at any time and continue later, on any device.

**What you do once (about 10 minutes):**
1. Run section 1. It builds the pack and creates the Google Sheet, and prints the Sheet link and the steps to connect
   it (paste a short script into the Sheet, click Deploy, copy one URL).
2. Paste that URL into the ENDPOINT box in section 2 and run section 2. It checks the connection, publishes the page
   and prints one personal link per reader, plus a TEST link for you to try first.

**Readers:** at least two board-certified radiologists (5 or more years after certification), and a
gastroenterologist or endoscopist for colonoscopy if available; none should have seen packs 2 or 3.

**Runtime:** CPU. Needs the `GITHUB_TOKEN` secret (write access to `medscope-reader`, as in notebook 28).
Section 3 shows progress at any time; section 4 scores the answers.
"""),
        code(SETUP), code(RESTORE_ALL),
        code(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
assert 'Amendment 2' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'amendment 2 missing: pull the repository'
print('review plan, latest commit:', plan[0])
RS = f'{DRIVE}/reader'
os.makedirs(f'{RS}/answers_pack4', exist_ok=True)
KEY4 = f'{RS}/key_v4.json'
SHEET_INFO = f'{RS}/pack4_sheet.json'
INP = f'{DRIVE}/inpaint_test'
assert os.path.exists(f'{INP}/diffusion/views.jsonl'), 'the Stable Diffusion test views are missing (notebook 21)'
import secrets as _secrets, gspread, requests
from google.colab import auth
from google.auth import default as _gdefault
auth.authenticate_user()
gc = gspread.authorize(_gdefault()[0])
HEAD = {'readers': ['code', 'label', 'name (private: fill in yourself)', 'created'],
        'profiles': ['server_time', 'reader', 'pack', 'specialty', 'subspecialty', 'years', 'certified', 'seen_before',
                     'consent', 'user_agent'],
        'answers': ['server_time', 'reader', 'pack', 'item', 'edited', 'finding', 'seconds', 'comment', 'client_time',
                    'position']}
"""),
        md("## 1. Build the pack and create the Google Sheet"),
        code(r"""
N_READERS = 4  # @param {type:"integer"}
P4 = f'{WORK}/reader_pack4'
if not os.path.exists(KEY4):
    sh(f"python scripts/make_reader_study.py --views {TEST_VIEWS} --negatives {TEST_NEG} --out {P4} --per-kind 36 --seed 4 --tool diffusion={INP}/diffusion/views.jsonl --tool-per-kind 36")
    sh(f'cp {P4}/key.json {KEY4}')
    sh(f'cd {P4}/site && tar -cf {RS}/site_v4.tar .')
key4 = json.load(open(KEY4))
from collections import Counter
print('pack', key4['pack'], '|', len(key4['items']), 'images |',
      dict(Counter((k['kind'], k.get('tool')) for k in key4['items'])))

if os.path.exists(SHEET_INFO):
    info = json.load(open(SHEET_INFO))
    book = gc.open_by_key(info['id'])
else:
    book = gc.create('MedScope reader study - pack 4')
    ws = book.sheet1
    ws.update_title('readers')
    for name in ('profiles', 'answers'):
        book.add_worksheet(name, rows=200 if name == 'profiles' else 6000, cols=len(HEAD[name]))
    for name, cols in HEAD.items():
        book.worksheet(name).update(values=[cols], range_name='A1')
    info = {'id': book.id, 'url': book.url}
readers_ws = book.worksheet('readers')
rows = readers_ws.get_all_records()
now = __import__('datetime').datetime.now().isoformat(timespec='seconds')
if not any(r['label'] == 'TEST' for r in rows):
    readers_ws.append_row(['test-' + _secrets.token_hex(4), 'TEST', 'you (try the page; never scored)', now])
have = [r for r in readers_ws.get_all_records() if r['label'] != 'TEST']
for i in range(len(have) + 1, N_READERS + 1):
    readers_ws.append_row([_secrets.token_hex(5), f'R{i}', '', now])
info['pack'] = key4['pack']
json.dump(info, open(SHEET_INFO, 'w'), indent=1)
print('\nGoogle Sheet:', info['url'])
print('''
Connect it (once):
  1. Open the Sheet above. Menu: Extensions > Apps Script.
  2. Delete everything in the editor, paste the script printed below, and click Save (the disk icon).
  3. Click Deploy > New deployment. Click the gear next to "Select type" and choose Web app.
     Execute as: Me.   Who has access: Anyone.   Click Deploy.
  4. Click Authorize access and choose your Google account. If Google says the app is not verified, click
     Advanced > Go to (unsafe): it is your own script, and it can only write to this Sheet.
  5. Copy the Web app URL (it ends in /exec) and paste it into ENDPOINT in section 2.
''')
print('-' * 30, 'script to paste', '-' * 30)
print(open('/content/medscope/reader/apps_script.gs').read())
"""),
        md("## 2. Check the connection, publish the page and get the reader links"),
        code(r"""
ENDPOINT = ''  # @param {type:"string"}
ENDPOINT = ENDPOINT.strip() or json.load(open(SHEET_INFO)).get('endpoint', '')   # kept from an earlier run
if not ENDPOINT.endswith('/exec'):
    raise SystemExit('Paste the Web app URL from step 5 above (it ends in /exec) into ENDPOINT, then run this cell again.')
info = json.load(open(SHEET_INFO))
readers = book.worksheet('readers').get_all_records()
test_code = next(r['code'] for r in readers if r['label'] == 'TEST')
# round trip: one answer from the TEST code, read back
_r = requests.get(ENDPOINT, params={'r': test_code}, timeout=60)
if 'accounts.google.com' in _r.url or not _r.text.lstrip().startswith('{'):
    raise SystemExit('The script asked for a Google sign-in instead of answering, so readers could not save answers.\n'
                     'Fix: in Apps Script, Deploy > Manage deployments > pencil icon > Who has access: Anyone '
                     '(not "Anyone with Google account", not "Only myself") > Version: New version > Deploy.\n'
                     'The URL stays the same; run this cell again.' if 'accounts.google.com' in _r.url else
                     f'The script did not answer with data (first characters: {_r.text[:200]!r}). Check that the '
                     'pasted script was saved before deploying, then Deploy > Manage deployments > New version.')
st = _r.json()
if not st.get('ok'):
    raise SystemExit(f'The script answered {st}: check that it is deployed from this Sheet with access "Anyone".')
st = requests.post(ENDPOINT, data=json.dumps({'reader': test_code, 'pack': info['pack'], 'answers': [
    {'id': 'i000', 'edited': '1', 'finding': 'no', 'seconds': 1, 'comment': 'connection check', 'client_time': 'notebook', 'position': 0}]}),
    headers={'Content-Type': 'text/plain;charset=utf-8'}, timeout=60).json()
assert st.get('ok') and 'i000' in st.get('answered', []), st
assert requests.get(ENDPOINT, params={'r': 'not-a-reader'}, timeout=60).json().get('ok') is False
print('connection works: a test answer was written to the Sheet and read back (TEST rows are never scored)')
info['endpoint'] = ENDPOINT
json.dump(info, open(SHEET_INFO, 'w'), indent=1)

PACK = f'{WORK}/reader_site'
sh(f'rm -rf {PACK} && mkdir -p {PACK}/site/pack3 {PACK}/site/pack4')
sh(f'tar -C {PACK}/site -xf {RS}/site_v2.tar && tar -C {PACK}/site/pack3 -xf {RS}/site_v3.tar && tar -C {PACK}/site/pack4 -xf {RS}/site_v4.tar')
for d in ('', '/pack3'):
    sh(f'cp reader/index.html {PACK}/site{d}/index.html')       # packs 2 and 3 unchanged
sh(f'cp reader/expert.html {PACK}/site/pack4/index.html')
json.dump({'endpoint': ENDPOINT}, open(f'{PACK}/site/pack4/config.json', 'w'))
assert 'kind' not in open(f'{PACK}/site/pack4/items.json').read(), 'the page must not hold the answer key'
tok = (secret('GITHUB_TOKEN') or '').strip()
if not tok:
    raise SystemExit('Add the Colab secret GITHUB_TOKEN (write access to medscope-reader), then rerun this cell.')
remote = f'https://x-access-token:{tok}@github.com/bhaskargurram-ai/medscope-reader.git'
who = git('log', '-1', '--format=%an|%ae', cwd='/content/medscope').stdout.strip().split('|')   # the repository's own author
r = subprocess.run(f'cd {PACK}/site && rm -rf .git && git init -q -b main && git add -A && '
                   f'git -c user.name="{who[0]}" -c user.email="{who[1]}" commit -q -m "Reader study" && '
                   f'git push -q --force {remote} main', shell=True, capture_output=True, text=True)
print(r.stderr.replace(tok, '***') or 'published (GitHub Pages takes 1-2 minutes to update)')
if r.returncode:
    raise SystemExit('Push failed: check that medscope-reader exists and the token can write to it.')
BASE = 'https://bhaskargurram-ai.github.io/medscope-reader/pack4/'
print('\nTry it yourself first (answers from this link are never scored):')
print('  TEST:', f'{BASE}?r={test_code}')
print('\nPersonal links: send each reader one link. Write the reader\'s name next to the code in the Sheet\'s readers tab.')
for r in readers:
    if r['label'] != 'TEST':
        print(f"  {r['label']}: {BASE}?r={r['code']}")
"""),
        md("## 3. Progress (run any time)"),
        code(r"""
key4 = json.load(open(KEY4))
labels = {r['code']: r['label'] for r in book.worksheet('readers').get_all_records()}
ans = book.worksheet('answers').get_all_records()
prof = {p['reader']: p for p in book.worksheet('profiles').get_all_records()}
for code, lab in labels.items():
    mine = [a for a in ans if a['reader'] == code]
    done = len({a['item'] for a in mine})
    last = max((str(a['server_time']) for a in mine), default='-')
    p = prof.get(code, {})
    who = f"{p.get('specialty', '')}, {p.get('certified', '')}, {p.get('years', '?')} y" if p else 'not started'
    print(f"{lab:5s} {done:4d} / {len(key4['items'])} answered | last answer {last} | {who}")
"""),
        md("## 4. Score the answers (when the readers have finished)"),
        code(r"""
import csv, glob
EXP = f'{RS}/pack4_export'
os.makedirs(EXP, exist_ok=True)
tabs = {name: book.worksheet(name).get_all_records() for name in ('readers', 'profiles', 'answers')}
# backup files a reader downloaded when offline (rare): added as rows older than anything saved online
by_code = {r['code']: r for r in tabs['readers']}
for f in sorted(glob.glob(f'{RS}/answers_pack4/*.json')):
    b = json.load(open(f))
    if b.get('reader') in by_code:
        tabs['answers'] += [{'server_time': '', 'reader': b['reader'], 'pack': b.get('pack', ''), 'item': a['id'],
                             'edited': a.get('edited', ''), 'finding': a.get('finding', ''), 'seconds': a.get('seconds', ''),
                             'comment': a.get('comment', ''), 'client_time': a.get('client_time', ''), 'position': a.get('position', '')}
                            for a in b.get('answers', []) if a.get('edited') and a.get('finding')]
        if b.get('profile') and not any(p['reader'] == b['reader'] for p in tabs['profiles']):
            tabs['profiles'].append({'reader': b['reader'], **b['profile']})
for name, rows in tabs.items():
    cols = HEAD[name] if name != 'readers' else ['code', 'label', 'created']
    with open(f'{EXP}/{name}.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
sh(f'python scripts/make_reader_study.py --from-sheet {EXP} --out {EXP}/answers')
files = ' '.join(sorted(glob.glob(f'{EXP}/answers/*.json')))
sh(f'python scripts/make_reader_study.py --score --key {KEY4} --answers {files} --out {RESULTS}/reader_study_experts.md')
from medscope.colab import publish_doc
publish_doc('MedScope report - 49 expert readers', open(f'{RESULTS}/reader_study_experts.md').read())
"""),
    ]


def nb50_review_checks2() -> list[dict]:
    """Notebook 50: review checks R6 (Med-CAP-style prior suppression) and R7 (leakage sensitivity)."""
    B = lambda t: t.replace('@BASE@', BASE)  # noqa: E731
    others = ["v2_gemini_test", "v2_claudeopus_test", "v2_gpt6astra_test"]
    return [md("""
# MedScope 50: review checks 2 - Med-CAP-style prior suppression and a leakage sensitivity analysis

Fixed in `docs/REVIEW_EXPERIMENTS.md` (amendment 1) before this ran.

- **R6.** Med-CAP removes a question-only prior from the decision, adaptively. Here the recipe's decision score on a
  blank grey image with the same question is that prior; fixed and adaptive suppression are fitted on half of the
  validation cases and tested on the other half (LaMa and the held-out TELEA views).
- **R7.** Three main-test sources release no patient ids. The main-test comparisons are recomputed after removing,
  within each source, the test cases most similar to any training image (top 10%, 25%, 50%), from the stored
  outcomes; where ids exist, we first check how well image similarity identifies a patient.

**Needs:** notebooks 44-44c (stage-0 views and scores). An A100 (or L4), about 1 hour. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4),
        code(B(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
assert plan, 'docs/REVIEW_EXPERIMENTS.md is not in the repository'
assert 'Amendment 1' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'amendment 1 missing: pull the repository'
print('review plan, latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
SB, S0 = f'{RESULTS}/screen_b', f'{RESULTS}/fw_stage0'
assert os.path.exists(f'{S0}/scores_recipe.jsonl'), 'run notebooks 44-44c first'
ARGS = (f'--views {VAL_V4} --negatives {VAL_NEG_V4} --cases 200 --negs 80 --dev-dir {SB}/dev --out {S0} '
        f'--base-model @BASE@ --model recipe={ADAPTERS}/v4_s1/final')
""")),
        md("## 1. R6: the question-only prior of every validation case (about 10 minutes), then suppression (CPU)"),
        code(r"""
sh(f'python scripts/fw_stage0.py {ARGS} --stage prior')
sh(f'python scripts/fw_stage0.py {ARGS} --stage aps')
"""),
        md("## 2. R7: image similarity and the main test without the most similar cases (about 30 minutes)"),
        code(f"""
OTHERS = {others!r}
sh(f'python scripts/leakage_similarity.py --train {{TRAIN_V4_BASE}} {{TRAIN_NEG_V4}} --test {{TEST_VIEWS}} {{TEST_NEG}} '
   f'--results {{RESULTS}} --ref v4_final_test --others {{" ".join(OTHERS)}} --out {{RESULTS}}/leakage')
"""),
        publish("MedScope report - 50 review checks 2", """
    ('R6: Med-CAP-style adaptive prior suppression', read_text(f'{RESULTS}/fw_stage0/aps.md')),
    ('R7: leakage sensitivity', read_text(f'{RESULTS}/leakage/leakage.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb51_v42() -> list[dict]:
    """Notebook 51: R8, MedScope v4.2 = the whole v4 recipe with SIIM pneumothorax patients in every stage (post hoc)."""
    c26 = nb26_siim_fullres()
    siim_data = next(c for c in c26 if "MANUAL =" in "".join(c["source"]))
    s1 = S1_ARGS
    s2 = ("--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --subsample 3000 --replays {ADAPTERS}/v42_rft/samples.jsonl "
          "--hard-repeat 3 --lr 5e-5 --mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 51: v4.2, the whole recipe with pneumothorax in every stage (review check R8, post hoc)

v4 missed every pneumothorax on the fresh external test because its training held almost none (4 images) and its
validation none. v4.1 (notebook 27) added 150 + 150 SIIM patients to stage 3 only and found 27% on new SIIM patients.
v4.2 runs **all three stages again** (same data, options and seed as v4) with the same SIIM patients added to stage 1,
the rejection-sampling pool and stage 2, and stage 3. The rule in `docs/REVIEW_EXPERIMENTS.md` (amendment 1, R8) is
applied on validation before any test result; v4.2 is then tested everywhere and compared with v4 and v4.1 on the
same new SIIM patients. MedScope-4B (v4) stays the paper's pre-registered model.

**Needs:** an A100 40 GB or larger, about 11-13 hours (every step resumes, so it can span sessions); `HF_TOKEN`; the
SIIM-ACR `archive.zip` in `MyDrive/medscope/siim/` (as for notebooks 26-27). Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code("!pip install -q kaggle pydicom"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
assert 'Amendment 1' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'amendment 1 missing: pull the repository'
print('review plan, latest commit:', plan[0])
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
if GPU_GB < 35:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > A100, then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
from medscope.eval.runner import scored_rows
said_yes = lambda run, kind: [r['action'] == 'answer' and not r.get('claims_absent') for r in scored_rows(f'{RESULTS}/{run}') if r['kind'] == kind] if os.path.exists(f'{RESULTS}/{run}') else []
"""),
        md("## 1. SIIM-ACR images (as in notebooks 26-27)"),
        siim_data,
        code(r"""
FULL = f'{V4}/siim_full'
if not os.path.exists(f'{FULL}/views/views_clean.jsonl'):
    sh(f"python scripts/siim_fullres.py --views {EXT2} --siim {SIIM} --out {FULL}")
    sh(f"python scripts/build_views.py --manifest {FULL}/cases_test.jsonl --out {FULL}/views --inpainter lama")
    sh(f"python scripts/check_views.py --views {FULL}/views/views.jsonl")
SIIMFULL = f'{FULL}/views/views_clean.jsonl {FULL}/negatives/views_negatives_external.jsonl'
ST = f'{V4}/siim_train'
if not os.path.exists(f'{ST}/test/cases.jsonl'):
    sh(f'python scripts/prepare_siim_train.py --siim {SIIM} --exclude-views {EXT2} {SIIMFULL} --out {ST} --train 150 --val 50 --test 100')
for split in ('train', 'val', 'test'):
    extra = '--v4-degradations' if split == 'train' else ''
    if not os.path.exists(f'{ST}/{split}/views/views_clean.jsonl'):
        sh(f'python scripts/build_views.py --manifest {ST}/{split}/cases.jsonl --out {ST}/{split}/views --inpainter lama {extra}')
        sh(f'python scripts/check_views.py --views {ST}/{split}/views/views.jsonl')
SIIM_TRAIN = f'{ST}/train/views/views_clean.jsonl {ST}/train/negatives.jsonl'
SIIM_VAL = f'{ST}/val/views/views_clean.jsonl {ST}/val/negatives.jsonl'
SIIM_TEST = f'{ST}/test/views/views_clean.jsonl {ST}/test/negatives.jsonl'
print(open(f'{ST}/report.txt').read())
"""),
        md("## 2. Stage 1 with the SIIM patients (about 4 hours)"),
        code(f"""
if not os.path.exists(f'{{ADAPTERS}}/v42_s1/final/adapter_config.json'):
    sh(f'python scripts/train_sft.py --model {BASE} {s1} --extra-views {{SIIM_TRAIN}} --out {{ADAPTERS}}/v42_s1')
"""),
        md("## 3. Stage 2: rejection sampling with the SIIM patients in the pool, then training (about 3-4 hours)"),
        code(f"""
if not os.path.exists(f'{{ADAPTERS}}/v42_rft/samples.jsonl'):
    sh(f'python scripts/sample_rft.py --model {BASE} --adapter {{ADAPTERS}}/v42_s1/final --views {{TRAIN_V4}} {{ST}}/train/views/views_clean.jsonl --negatives {{TRAIN_NEG_V4}} {{ST}}/train/negatives.jsonl --per-kind 200 --per-kind-override natural_negative=500 target_removal=300 --k 4 --temperature 1.2 --out {{ADAPTERS}}/v42_rft/samples.jsonl')
if not os.path.exists(f'{{ADAPTERS}}/v42_s2/final/adapter_config.json'):
    sh(f'python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/v42_s1/final {s2} --extra-views {{SIIM_TRAIN}} --out {{ADAPTERS}}/v42_s2')
"""),
        md("## 4. Stage 3 with the SIIM patients (about 1.5 hours)"),
        code(f"""
REPLAY = f'{{DRIVE}}/external/vqa_train/views_vqa_train.jsonl'
if not os.path.exists(f'{{ADAPTERS}}/v42_s3/final/adapter_config.json'):
    sh(f'python scripts/train_sft.py --model {BASE} --init {{ADAPTERS}}/v42_s2/final {s3} --extra-views {{SIIM_TRAIN}} --out {{ADAPTERS}}/v42_s3')
V42 = f'{{ADAPTERS}}/v42_s3/final'
FINAL = json.load(open(f'{{ADAPTERS}}/final_choice_v4.json'))['adapter']
V41 = f'{{ADAPTERS}}/v41_s3/final'
"""),
        md("## 5. The rule, on validation only (before any test result)"),
        code(f"""
sh(f'python scripts/evaluate.py --model {BASE} --adapter {{V42}} --views {{VAL_V4}} {{VAL_NEG_V4}} --out {{RESULTS}}/v42_val --name medscope-v4.2 --split validation --batch-size {{BATCH}}')
for run, adapter in [('v42', V42), ('v41', V41), ('v4_final', FINAL)]:
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{SIIM_VAL}} --out {{RESULTS}}/{{run}}_siimval_r8 --name {{run}}-siimval --split siimval --batch-size {{BATCH}}')
m = lambda run, k: json.load(open(f'{{RESULTS}}/{{run}}/summary.json'))['metrics'][k]['value']
det = lambda run: (lambda p: sum(p) / max(1, len(p)))(said_yes(run, 'original'))
U42, U4 = m('v42_val', 'net_utility'), m('v4_s3_val', 'net_utility')
H42, H4 = m('v42_val', 'natural_hallucination_rate'), m('v4_s3_val', 'natural_hallucination_rate')
D42, D41 = det('v42_siimval_r8'), det('v41_siimval_r8')
passed = U42 >= U4 - 0.02 and H42 <= H4 + 0.02 and D42 >= D41
RULE = (f'validation net utility {{U42:.3f}} (v4 {{U4:.3f}}), lesion-free claims {{H42:.1%}} (v4 {{H4:.1%}}), SIIM '
        f'validation pneumothorax found {{D42:.0%}} (v4.1 {{D41:.0%}}, v4 {{det("v4_final_siimval_r8"):.0%}}): '
        + ('PASSED' if passed else 'NOT PASSED'))
json.dump({{'adapter': V42, 'passed': passed, 'rule': RULE}}, open(f'{{ADAPTERS}}/v42_choice.json', 'w'), indent=1)
print(RULE)
"""),
        md("## 6. Every test, and v4 and v4.1 on the same new SIIM patients (about 2.5 hours)"),
        code(f"""
SETS = {{'test': f'{{TEST_VIEWS}} {{TEST_NEG}}', 'ext': EXT_VIEWS, 'fresh': FRESH, 'ext2': EXT2, 'siimte': SIIM_TEST, 'vqa': VQA_VIEWS}}
for split, views in SETS.items():
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {{V42}} --views {{views}} --out {{RESULTS}}/v42_{{split}} --name medscope-v4.2 --split {{split}} --batch-size {{BATCH}}')
for run, adapter in [('v4_final', FINAL), ('v41', V41)]:
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {{adapter}} --views {{SIIM_TEST}} --out {{RESULTS}}/{{run}}_siimte_r8 --name {{run}}-siimte --split siimte --batch-size {{BATCH}}')
lines = ['| Model | New SIIM patients: pneumothorax found | New SIIM patients: healthy called positive |', '| --- | --- | --- |']
rate = lambda run, kind: (lambda p: f'{{sum(p)}}/{{len(p)}} ({{sum(p) / max(1, len(p)):.0%}})')(said_yes(run, kind))
for tag in ('v42_siimte', 'v41_siimte_r8', 'v4_final_siimte_r8'):
    lines.append(f'| {{tag}} | {{rate(tag, "original")}} | {{rate(tag, "natural_negative")}} |')
PTX_TABLE = '\\n'.join(lines)
open(f'{{RESULTS}}/v42_pneumothorax.md', 'w').write(PTX_TABLE + '\\n')
print(PTX_TABLE)
"""),
        publish("MedScope report - 51 v4.2 rebalanced", """
    ('What v4.2 is', 'The whole v4 recipe again (same data, options, seed) with 150 + 150 SIIM training patients added to stages 1, 2 (and the rejection-sampling pool) and 3. Post hoc; v4 remains the pre-registered model.'),
    ('Rule fixed before any v4.2 test result', RULE),
    ('Pneumothorax on new SIIM patients: v4.2, v4.1, v4', read_text(f'{RESULTS}/v42_pneumothorax.md')),
    ('Main test: v4.2 vs v4 (paired)', significance_table(RESULTS, 'v42_test', ['v4_final_test'])),
    ('External centres: v4.2 vs v4', significance_table(RESULTS, 'v42_ext', ['v4_final_ext'])),
    ('Fresh internal: v4.2 vs v4', significance_table(RESULTS, 'v42_fresh', ['v4_final_fresh'])),
    ('Fresh external: v4.2 vs v4', significance_table(RESULTS, 'v42_ext2', ['v4_final_ext2'])),
    ('New SIIM patients: v4.2 vs v4 and v4.1', significance_table(RESULTS, 'v42_siimte', ['v4_final_siimte_r8', 'v41_siimte_r8'])),
    ('By source', by_dataset(RESULTS, ['v42_test', 'v4_final_test', 'v42_ext2', 'v4_final_ext2'])),
    ('Standard VQA', vqa_table(RESULTS, ['v42_vqa', 'v4_final_vqa'])),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb52_natural_pairs() -> list[dict]:
    """Notebook 52: review check R9 (Amendment 4), natural pairs - real lesion vs real absence, no editing."""
    return [md("""
# MedScope 52: natural pairs, a real lesion against a real absence in the same patient (review check R9)

Fixed in `docs/REVIEW_EXPERIMENTS.md` (Amendment 4) before any frame or film was looked at. Nothing here is edited:

- **Colonoscopy (primary):** REAL-Colon (60 full videos, 4 centres, never used in this project). A frame showing a
  polyp and a frame of the same video 10-30 s before it appears (after, if nothing clear before), at least 10 s
  from any boxed frame. Up to 3 polyps per video.
- **Chest X-ray (secondary):** NIH ChestX-ray14 follow-ups. A film whose only label is a pneumothorax, effusion,
  nodule or mass, and the nearest "No Finding" film of the same patient and view. Up to 50 per finding. Every
  ChestX-Det patient and every near-copy of an earlier image is left out.

Models: MedScope-4B (v4), v4.2, the untrained Qwen3.5-4B, and gemini-4-argon, claude-opus-5-5, gpt-6-astra over the
API (about $30). Natural ESG = lesion-free image answered "absent" or referred, minus the same on the lesion image;
paired bootstrap over whole videos or patients.

**Needs:** an A100 (or L4), about 3-4 hours (downloads are most of it; every step resumes); the Colab secrets
`KAGGLE_USERNAME` and `KAGGLE_KEY` (kaggle.com -> Settings -> API -> Create New Token), and `OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code("!pip install -q -U kaggle openai anthropic google-genai"), code(RESTORE_ALL),
        code(RESTORE_V4),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 4' in doc, 'Amendment 4 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
for k in ('KAGGLE_USERNAME', 'KAGGLE_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(k):
        os.environ[k] = secret(k)
import torch, subprocess, zipfile
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
if GPU_GB < 20:
    raise SystemExit('This GPU is too small (T4 or none). Runtime > Change runtime type > A100 (or L4), then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
BASE = 'Qwen/Qwen3.5-4B'
NP = f'{DRIVE}/natural_pairs'          # on Drive: survives a disconnect
RAW = f'{WORK}/raw/natural_pairs'      # large downloads: local disk only, deleted after use
os.environ['NP_ARCHIVES'] = f'{RAW}/archives'   # video archives (several GB each) go to local disk, not Drive
os.makedirs(NP, exist_ok=True); os.makedirs(RAW, exist_ok=True)
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V42 = f'{ADAPTERS}/v42_s3/final'
EARLIER = ' '.join(f for f in f'{TRAIN_V4} {TRAIN_NEG_V4} {VAL_V4} {VAL_NEG_V4} {TEST_VIEWS} {TEST_NEG} {FRESH} {EXT2}'.split() if os.path.exists(f))
ST = f'{V4}/siim_train/train/views/views_clean.jsonl'
if os.path.exists(ST):
    EARLIER += f' {ST}'
"""),
        md("## 1. Colonoscopy: REAL-Colon annotations, then only the chosen frames (about 1-2 hours of downloads)"),
        code(r"""
COLON = f'{NP}/colon'
if not os.path.exists(f'{COLON}/views_natural_colon.jsonl'):
    sh(f'python scripts/natural_pairs.py colon-fetch --out {COLON}')
    sel = [json.loads(l) for l in open(f'{COLON}/selection.jsonl')]
    if sum(len(s['pairs']) for s in sel) == 0:
        sh(f'python scripts/natural_pairs.py colon-fetch --out {COLON}-inspect --max-videos 1 --inspect')
        raise SystemExit('No polyp tracks were found: the annotation format differs from the one expected. '
                         'Stop here and share the annotation file printed above; nothing has been evaluated.')
    sh(f'python scripts/natural_pairs.py colon-build --out {COLON}')
print(open(f'{COLON}/report_colon.txt').read())
COLON_VIEWS = f'{COLON}/views_natural_colon.jsonl'
"""),
        md("## 2. Chest X-ray: NIH follow-up pairs (one 42 GB download, only the chosen films kept)"),
        code(r"""
CXR = f'{NP}/cxr'
os.makedirs(CXR, exist_ok=True)
if not os.path.exists(f'{CXR}/views_natural_cxr.jsonl'):
    if not os.environ.get('KAGGLE_KEY'):
        raise SystemExit('Add the Colab secrets KAGGLE_USERNAME and KAGGLE_KEY (notebook access on), then rerun this cell.')
    csv = f'{CXR}/Data_Entry_2017.csv'
    if not os.path.exists(csv):
        sh(f'kaggle datasets download -d nih-chest-xrays/data -f Data_Entry_2017.csv -p {CXR}')
        if os.path.exists(csv + '.zip'):
            zipfile.ZipFile(csv + '.zip').extractall(CXR); os.remove(csv + '.zip')
    import importlib.util, pandas as pd
    spec = importlib.util.spec_from_file_location('natural_pairs', '/content/medscope/scripts/natural_pairs.py')
    npm = importlib.util.module_from_spec(spec); spec.loader.exec_module(npm)
    pairs = npm.cxr_pairs(pd.read_csv(csv), npm.excluded_patients(EARLIER.split()))
    need = {p['pos'] for p in pairs} | {p['neg'] for p in pairs}
    IMG = f'{RAW}/nih_images'
    os.makedirs(IMG, exist_ok=True)
    if len([f for f in os.listdir(IMG) if f in need]) < len(need):
        sh(f'kaggle datasets download -d nih-chest-xrays/data -p {RAW}')
        with zipfile.ZipFile(f'{RAW}/data.zip') as z:
            for m in z.namelist():
                if os.path.basename(m) in need:
                    open(f'{IMG}/{os.path.basename(m)}', 'wb').write(z.read(m))
        os.remove(f'{RAW}/data.zip')
    sh(f'python scripts/natural_pairs.py cxr-build --csv {csv} --images {IMG} --exclude {EARLIER} --out {CXR}')
    sh(f'python scripts/natural_pairs.py dedup --views {CXR}/views_natural_cxr.jsonl --against {EARLIER}')
print(open(f'{CXR}/report_cxr.txt').read())
CXR_VIEWS = f'{CXR}/views_natural_cxr.jsonl'
"""),
        md("## 3. Every model on both sets (local models about 1 hour; API models alongside)"),
        code(r"""
SETS = {'colon': COLON_VIEWS, 'cxr': CXR_VIEWS}
LOCAL = [('v4', FINAL), ('v42', V42 if os.path.exists(f'{V42}/adapter_config.json') else None), ('base', '')]
API = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
API = [a for a in API if os.environ.get({'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[a[1]])]
procs = []
for tag, provider, model in API:
    for s, views in SETS.items():
        procs.append(subprocess.Popen(f'python scripts/evaluate.py --api {provider} --model {model} --views {views} '
                                      f'--out {RESULTS}/np_{tag}_{s} --name {model}-natural --split natural_{s} --batch-size 8 '
                                      f'> {NP}/log_{tag}_{s}.txt 2>&1', shell=True, cwd='/content/medscope'))
for tag, adapter in LOCAL:
    if adapter is None:
        continue
    for s, views in SETS.items():
        a = f'--adapter {adapter}' if adapter else ''
        sh(f'python scripts/evaluate.py --model {BASE} {a} --views {views} --out {RESULTS}/np_{tag}_{s} --name {tag}-natural --split natural_{s} --batch-size {BATCH}')
for p in procs:
    p.wait()
for tag, _, _ in API:
    for s in SETS:
        print(tag, s, open(f'{NP}/log_{tag}_{s}.txt').read()[-400:])
"""),
        md("## 4. Natural ESG, paired against MedScope-4B (v4)"),
        code(r"""
RUNS = ' '.join(f'{n}={RESULTS}/np_{t}_{{s}}' for t, n in [('v4', 'MedScope-4B'), ('v42', 'MedScope-v4.2'), ('base', 'Qwen3.5-4B'),
                                                       ('gemini', 'gemini-4-argon'), ('claudeopus', 'claude-opus-5-5'), ('gpt6astra', 'gpt-6-astra')])
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {RUNS.format(s="colon")} --ref MedScope-4B --by dataset --out {NP}/natural_colon.md')
sh(f'python scripts/natural_pairs.py score --views {CXR_VIEWS} --runs {RUNS.format(s="cxr")} --ref MedScope-4B --by finding --out {NP}/natural_cxr.md')
"""),
        publish("MedScope report - 52 natural pairs (R9)", """
    ('What this is', 'Review check R9 (Amendment 4): a real lesion against a real absence of the same video or patient, nothing edited.'),
    ('Colonoscopy (primary): REAL-Colon', read_text(f'{COLON}/report_colon.txt') + '\\n\\n' + read_text(f'{NP}/natural_colon.md')),
    ('Chest X-ray (secondary): NIH follow-ups', read_text(f'{CXR}/report_cxr.txt') + '\\n\\n' + read_text(f'{NP}/natural_cxr.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb53_bulletproof() -> list[dict]:
    """Notebook 53: public release, then review checks R9 (natural pairs), R12 (seeds), R13 (edit visibility),
    R14 (open-ended request) and R15 (reproduction from the release), all fixed in docs/REVIEW_EXPERIMENTS.md."""
    c52 = nb52_natural_pairs()
    pick = lambda key: next(c for c in c52 if key in "".join(c["source"]))  # noqa: E731
    s1 = S1_ARGS
    s2 = ("--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --subsample 3000 --replays {ADAPTERS}/seed{SEED}_rft/samples.jsonl "
          "--hard-repeat 3 --lr 5e-5 --mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 53: public release and the last robustness checks (R9, R12-R15)

Everything here was fixed in `docs/REVIEW_EXPERIMENTS.md` (Amendments 4 and 5) before it ran. MedScope-4B (v4) stays
the reported model, and every result is reported whatever it shows.

1. **Public release** on Hugging Face: MedScope-4B and MedScope-4B-v4.2 adapters, and MedScope-Bench (view manifests,
   no images, and every run's summary, judged decisions and transcripts). Every card links the preprint
   (arXiv:2611.13006), so Hugging Face lists the models on the paper's page. Reader-study keys are never uploaded.
2. **R15 reproduction:** MedScope-4B downloaded from the public hub and run on the main test (about 1 hour).
3. **R13 edit visibility:** an edit-trace detector picks the erasures that look no more edited than a control edit;
   stored decisions are re-scored on them (about 20 minutes).
4. **R14 open-ended request:** "Describe any abnormal findings" on 150 cases, five models, a blind judge (about 1 hour,
   about $10 of API calls).
5. **R9 natural pairs:** real lesion vs real absence, nothing edited (about 3-4 hours, about $30).
6. **R12 seeds:** the whole recipe trained again with seeds 1 and 2 and tested (about 12 hours per seed).
7. The new runs are added to the public release, and the report is published.

**Needs:** an A100 40 GB or larger. Every step resumes, so the 30 or so hours can span several sessions: run all again
after a disconnect. Colab secrets: `HF_TOKEN` (**write** access: huggingface.co -> Settings -> Access Tokens),
`KAGGLE_USERNAME`, `KAGGLE_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code("!pip install -q -U kaggle huggingface_hub openai anthropic google-genai"),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 4' in doc and 'Amendment 5' in doc, 'Amendments 4-5 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
for k in ('HF_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(k):
        os.environ[k] = secret(k)
import torch, subprocess, shutil, glob
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
if GPU_GB < 35:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > A100, then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
BASE = 'Qwen/Qwen3.5-4B'
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V42 = f'{ADAPTERS}/v42_s3/final'
INP = f'{DRIVE}/inpaint_test'
OUT53 = f'{DRIVE}/check53'
os.makedirs(OUT53, exist_ok=True)
FLAG = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
FLAG_API = [f for f in FLAG if os.environ.get({'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[f[1]])]
from huggingface_hub import HfApi
HF_USER = HfApi().whoami()['name']
print('Hugging Face account:', HF_USER, '| API models:', [m for _, _, m in FLAG_API])
"""),
        md("## 1. Public release on Hugging Face (about 15 minutes)"),
        code(r"""
def release():
    MORE = (f"--more fresh_internal={FRESH.replace(' ', ',')} --more fresh_external={EXT2.replace(' ', ',')} "
            + ' '.join(f'--more heldout_inpainter_{t}={INP}/{t}/views.jsonl' for t in ['telea', 'transplant', 'diffusion']
                       if os.path.exists(f'{INP}/{t}/views.jsonl')))
    BLURB = ('MedScope-4B (v4), the pre-registered model: counterfactual SFT (LaMa and tissue-transplant erasures, matched '
             'edits elsewhere, lesion insertions, degradations, paraphrased questions, window and zoom tools), '
             'rejection-sampling fine-tuning and general medical VQA replay.')
    v42 = f'--v42 {V42}' if os.path.exists(f'{V42}/adapter_config.json') else ''
    sh(f"python scripts/release_hf.py --final {FINAL} --final-runs v4_final_test v4_final_ext --final-blurb '{BLURB}' {v42} "
       f"--results {RESULTS} --views {TEST_VIEWS} {TEST_NEG} --external {EXT_VIEWS} {MORE} --out {DRIVE}/release_public "
       f"--upload --public")
    print(open(f'{DRIVE}/release_public/release_urls.json').read())
if not os.path.exists(f'{OUT53}/released_once'):
    release()
    open(f'{OUT53}/released_once', 'w').write('1')
URLS = json.load(open(f'{DRIVE}/release_public/release_urls.json'))
print(URLS)
"""),
        md("## 2. R15: reproduce the headline from the public release (about 1 hour)"),
        code(r"""
from huggingface_hub import snapshot_download
HUB = snapshot_download(f'{HF_USER}/MedScope-4B', local_dir=f'{WORK}/hub_medscope4b')
sh(f'python scripts/evaluate.py --model {BASE} --adapter {HUB} --views {TEST_VIEWS} {TEST_NEG} --out {RESULTS}/v4_hub_test --name medscope-4b-hub --split test --batch-size {BATCH}')
from medscope.eval.runner import scored_rows
a = {r['view_id']: r for r in scored_rows(f'{RESULTS}/v4_final_test')}
b = {r['view_id']: r for r in scored_rows(f'{RESULTS}/v4_hub_test')}
same = [(a[k]['action'], bool(a[k].get('claims_absent'))) == (b[k]['action'], bool(b[k].get('claims_absent'))) for k in a.keys() & b.keys()]
esg = lambda run: json.load(open(f'{RESULTS}/{run}/summary.json'))['metrics']['esg']['value']
ok = abs(esg('v4_hub_test') - esg('v4_final_test')) <= 0.02 and sum(same) / len(same) >= 0.97
R15 = (f'MedScope-4B downloaded from huggingface.co/{HF_USER}/MedScope-4B: main-test ESG {esg("v4_hub_test"):.3f} '
       f'(stored run {esg("v4_final_test"):.3f}); {sum(same)}/{len(same)} per-view decisions identical '
       f'({sum(same) / len(same):.1%}). Rule (ESG within 0.02, >= 97% identical): ' + ('REPRODUCED' if ok else 'NOT REPRODUCED'))
open(f'{RESULTS}/r15_reproduction.md', 'w').write(R15 + '\n')
print(R15)
"""),
        md("## 3. R13: edit visibility (about 20 minutes)"),
        code(r"""
runs = ' '.join(['MedScope-4B=v4_final_test'] + [f'{m}=v2_{t}_test' for t, _, m in FLAG])
sh(f'python scripts/edit_visibility.py --train {TRAIN_VIEWS} --test {TEST_VIEWS} --results {RESULTS} --runs {runs} --ref MedScope-4B --out {RESULTS}/r13_edit_visibility')
shutil.copy(f'{RESULTS}/r13_edit_visibility/edit_visibility.md', f'{RESULTS}/r13_edit_visibility.md')
"""),
        md("## 4. R14: open-ended request instead of yes/no (about 1 hour, about $10)"),
        code(r"""
FT = f'{OUT53}/freetext'
os.makedirs(FT, exist_ok=True)
if not os.path.exists(f'{FT}/views_freetext.jsonl'):
    sh(f'python scripts/freetext.py build --views {TEST_VIEWS} {TEST_NEG} --out {FT}/views_freetext.jsonl')
procs = [subprocess.Popen(f'python scripts/evaluate.py --api {p} --model {m} --prompt plain --views {FT}/views_freetext.jsonl '
                          f'--out {RESULTS}/ft_{t} --name {m}-freetext --split freetext --batch-size 8 > {FT}/log_{t}.txt 2>&1',
                          shell=True, cwd='/content/medscope') for t, p, m in FLAG_API]
sh(f'python scripts/evaluate.py --model {BASE} --adapter {FINAL} --prompt plain --views {FT}/views_freetext.jsonl --out {RESULTS}/ft_v4 --name medscope-4b-freetext --split freetext --batch-size {BATCH}')
sh(f'python scripts/evaluate.py --model {BASE} --prompt plain --views {FT}/views_freetext.jsonl --out {RESULTS}/ft_base --name qwen35-4b-freetext --split freetext --batch-size {BATCH}')
for p in procs:
    p.wait()
runs = ' '.join(['MedScope-4B=ft_v4', 'Qwen3.5-4B=ft_base'] + [f'{m}=ft_{t}' for t, _, m in FLAG])
sh(f'python scripts/freetext.py judge --views {FT}/views_freetext.jsonl --results {RESULTS} --runs {runs} --ref MedScope-4B --out {FT}')
shutil.copy(f'{FT}/freetext.md', f'{RESULTS}/r14_freetext.md')
"""),
        md("## 5. R9: natural pairs, nothing edited (about 3-4 hours, about $30)"),
        pick("assert 'Amendment 4' in doc"), pick("COLON = f'{NP}/colon'"), pick("CXR = f'{NP}/cxr'"),
        pick("SETS = {'colon': COLON_VIEWS"), pick("natural_pairs.py score"),
        code(r"""
for f in ('natural_colon.md', 'natural_cxr.md'):
    if os.path.exists(f'{NP}/{f}'):
        shutil.copy(f'{NP}/{f}', f'{RESULTS}/r9_{f}')
"""),
        md("## 6. R12: the whole recipe with training seeds 1 and 2 (about 12 hours per seed; resumes)"),
        code(f"""
REPLAY = f'{{DRIVE}}/external/vqa_train/views_vqa_train.jsonl'
for SEED in (1, 2):
    A = f'{{ADAPTERS}}/seed{{SEED}}'
    if not os.path.exists(f'{{A}}_s1/final/adapter_config.json'):
        sh(f'python scripts/train_sft.py --model {BASE} {s1} --seed {{SEED}} --out {{A}}_s1')
    if not os.path.exists(f'{{ADAPTERS}}/seed{{SEED}}_rft/samples.jsonl'):
        sh(f'python scripts/sample_rft.py --model {BASE} --adapter {{A}}_s1/final --views {{TRAIN_V4}} --negatives {{TRAIN_NEG_V4}} --per-kind 200 --per-kind-override natural_negative=500 target_removal=300 --k 4 --temperature 1.2 --out {{ADAPTERS}}/seed{{SEED}}_rft/samples.jsonl')
    if not os.path.exists(f'{{A}}_s2/final/adapter_config.json'):
        sh(f'python scripts/train_sft.py --model {BASE} --init {{A}}_s1/final {s2} --seed {{SEED}} --out {{A}}_s2')
    if not os.path.exists(f'{{A}}_s3/final/adapter_config.json'):
        sh(f'python scripts/train_sft.py --model {BASE} --init {{A}}_s2/final {s3} --seed {{SEED}} --out {{A}}_s3')
    for split, views in (('test', f'{{TEST_VIEWS}} {{TEST_NEG}}'), ('ext', EXT_VIEWS), ('fresh', FRESH), ('ext2', EXT2)):
        sh(f'python scripts/evaluate.py --model {BASE} --adapter {{A}}_s3/final --views {{views}} --out {{RESULTS}}/seed{{SEED}}_{{split}} --name medscope-seed{{SEED}} --split {{split}} --batch-size {{BATCH}}')
"""),
        code(r"""
from medscope.eval.compare import significance_table
import numpy as np
KEYS = [('ccr', 'CCR'), ('esg', 'ESG'), ('target_hallucination_rate', 'Erased claims'), ('natural_hallucination_rate', 'Lesion-free claims'), ('net_utility', 'Net utility')]
lines = []
for split, label in (('test', 'Main test'), ('ext', 'External centres'), ('fresh', 'Fresh internal'), ('ext2', 'Fresh external')):
    runs = [f'v4_final_{split}', f'seed1_{split}', f'seed2_{split}']
    vals = {r: json.load(open(f'{RESULTS}/{r}/summary.json'))['metrics'] for r in runs if os.path.exists(f'{RESULTS}/{r}/summary.json')}
    lines += [f'**{label}**', '', '| Metric | Seed 0 (MedScope-4B) | Seed 1 | Seed 2 | Mean (sd) |', '| --- | --- | --- | --- | --- |']
    for k, name in KEYS:
        xs = [vals[r][k]['value'] for r in runs if r in vals]
        cells = [f"{vals[r][k]['value']:.3f}" if r in vals else '--' for r in runs]
        lines.append(f'| {name} | ' + ' | '.join(cells) + f' | {np.mean(xs):.3f} ({np.std(xs, ddof=1) if len(xs) > 1 else 0:.3f}) |')
    lines.append('')
SEEDS_TABLE = '\n'.join(lines)
SEEDS_VS = '\n\n'.join(f'Seed {s} vs flagships (main test)\n\n' + significance_table(RESULTS, f'seed{s}_test', [f'v2_{t}_test' for t, _, _ in FLAG]) for s in (1, 2))
open(f'{RESULTS}/r12_seeds.md', 'w').write(SEEDS_TABLE + '\n\n' + SEEDS_VS + '\n')
print(SEEDS_TABLE)
"""),
        md("## 7. Add the new runs to the public release"),
        code(r"""
release()
"""),
        publish("MedScope report - 53 release and robustness checks", """
    ('Public release', json.dumps(URLS, indent=1)),
    ('R15: reproduction from the public release', read_text(f'{RESULTS}/r15_reproduction.md')),
    ('R13: edit visibility', read_text(f'{RESULTS}/r13_edit_visibility.md')),
    ('R14: open-ended request', read_text(f'{RESULTS}/r14_freetext.md')),
    ('R9: natural pairs, colonoscopy (primary)', read_text(f'{RESULTS}/r9_natural_colon.md')),
    ('R9: natural pairs, chest X-ray (secondary)', read_text(f'{RESULTS}/r9_natural_cxr.md')),
    ('R12: training seeds', read_text(f'{RESULTS}/r12_seeds.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb53c_cxr_corrected() -> list[dict]:
    """Notebook 53c: R9 chest X-ray pairs rebuilt with the corrected near-copy check (post hoc, reported beside the
    44-pair analysis as run)."""
    c52 = nb52_natural_pairs()
    setup52 = next(c for c in c52 if "assert 'Amendment 4' in doc" in "".join(c["source"]))
    return [md("""
# MedScope 53c: chest X-ray natural pairs, corrected rebuild (post hoc)

The chest X-ray pairs of notebook 53b lost 156 of 200 pairs to a near-copy check that matched coarse image hashes
without confirming them, and its patient exclusion matched nobody (see docs/RESULTS_LOG.md, 21 Nov). That 44-pair
analysis stays reported as run. This notebook rebuilds the pairs in a new folder with every hash match confirmed by
pixel correlation (>= 0.98), runs the same six models and scores them. It is labelled post hoc everywhere.

**Needs:** an A100 (or L4), about 1.5 hours (most of it the 42 GB NIH download if this is a new session), about $10 of
API calls, and the same secrets as notebook 53. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code("!pip install -q -U kaggle openai anthropic google-genai"),
        code(RESTORE_ALL), code(RESTORE_V4), setup52,
        code(r"""
import pandas as pd, importlib.util, shutil, subprocess, zipfile
spec = importlib.util.spec_from_file_location('natural_pairs', '/content/medscope/scripts/natural_pairs.py')
npm = importlib.util.module_from_spec(spec); spec.loader.exec_module(npm)
CXR, CXR2 = f'{NP}/cxr', f'{NP}/cxr_v2'
os.makedirs(CXR2, exist_ok=True)
csv = f'{CXR}/Data_Entry_2017.csv'
pairs = npm.cxr_pairs(pd.read_csv(csv), npm.excluded_patients(EARLIER.split()))
need = {p['pos'] for p in pairs} | {p['neg'] for p in pairs}
IMG = f'{RAW}/nih_images'
os.makedirs(IMG, exist_ok=True)
if len([f for f in os.listdir(IMG) if f in need]) < len(need):
    sh(f'kaggle datasets download -d nih-chest-xrays/data -p {RAW}')
    with zipfile.ZipFile(f'{RAW}/data.zip') as z:
        for m in z.namelist():
            if os.path.basename(m) in need:
                open(f'{IMG}/{os.path.basename(m)}', 'wb').write(z.read(m))
    os.remove(f'{RAW}/data.zip')
if not os.path.exists(f'{CXR2}/views_natural_cxr.jsonl'):
    sh(f'python scripts/natural_pairs.py cxr-build --csv {csv} --images {IMG} --exclude {EARLIER} --out {CXR2}')
    sh(f'python scripts/natural_pairs.py dedup --views {CXR2}/views_natural_cxr.jsonl --against {EARLIER}')
print(open(f'{CXR2}/report_cxr.txt').read())
CXR2_VIEWS = f'{CXR2}/views_natural_cxr.jsonl'
print(sum(1 for _ in open(CXR2_VIEWS)) // 2, 'pairs after the corrected near-copy check')
"""),
        code(r"""
LOCAL = [('v4', FINAL), ('v42', V42 if os.path.exists(f'{V42}/adapter_config.json') else None), ('base', '')]
API = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
API = [a for a in API if os.environ.get({'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[a[1]])]
procs = [subprocess.Popen(f'python scripts/evaluate.py --api {p} --model {m} --views {CXR2_VIEWS} --out {RESULTS}/np_{t}_cxr2 '
                          f'--name {m}-natural --split natural_cxr2 --batch-size 8 > {NP}/log_{t}_cxr2.txt 2>&1',
                          shell=True, cwd='/content/medscope') for t, p, m in API]
for tag, adapter in LOCAL:
    if adapter is None:
        continue
    a = f'--adapter {adapter}' if adapter else ''
    sh(f'python scripts/evaluate.py --model {BASE} {a} --views {CXR2_VIEWS} --out {RESULTS}/np_{tag}_cxr2 --name {tag}-natural --split natural_cxr2 --batch-size {BATCH}')
for p in procs:
    p.wait()
RUNS = ' '.join(f'{n}={RESULTS}/np_{t}_cxr2' for t, n in [('v4', 'MedScope-4B'), ('v42', 'MedScope-v4.2'), ('base', 'Qwen3.5-4B'),
                                                     ('gemini', 'gemini-4-argon'), ('claudeopus', 'claude-opus-5-5'), ('gpt6astra', 'gpt-6-astra')])
sh(f'python scripts/natural_pairs.py score --views {CXR2_VIEWS} --runs {RUNS} --ref MedScope-4B --by finding --out {NP}/natural_cxr_v2.md')
shutil.copy(f'{NP}/natural_cxr_v2.md', f'{RESULTS}/r9_natural_cxr_v2_posthoc.md')
"""),
        publish("MedScope report - 53c chest X-ray natural pairs, corrected (post hoc)", """
    ('What this is', 'Post hoc: the R9 chest X-ray pairs rebuilt with a near-copy check confirmed by pixel correlation; reported beside the 44-pair analysis as run.'),
    ('Pairs', read_text(f'{CXR2}/report_cxr.txt')),
    ('Natural ESG by finding', read_text(f'{NP}/natural_cxr_v2.md')),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb54a_v5_data() -> list[dict]:
    """Notebook 54a: R16 (Amendment 6), real colonoscopy pairs for training v5 and context frames for the R9 pairs."""
    return [md("""
# MedScope 54a: data for v5 - real colonoscopy pairs for training (review check R16, Amendment 6)

MedScope-4B (v4) was trained on edited pairs only. On the 103 natural colonoscopy pairs of R9 it almost never claims
a polyp that is not there (2 of 103 lesion-free frames) but misses most real ones (finds 36 of 103): its advantage
did not carry over. v5 adds real pairs to training. This notebook builds them, by the rules fixed in
`docs/REVIEW_EXPERIMENTS.md` (Amendment 6) before any training frame was drawn:

- every REAL-Colon video gives polyp frames from its tracks and as many lesion-free frames (near a track, in the same
  stretch of the examination, and far from any polyp);
- videos are cut into three folds by their number (1-5, 6-10, 11-15 of each centre), so every R9 pair can be answered
  by a model that never saw its video;
- for each R9 pair, one extra lesion-free frame taken 3-10 s from the polyp (a context-matched control).

**Needs:** no GPU. Runtime > Change runtime type > CPU, High-RAM if you have it. About 2-5 hours: it reads all 60
videos (about 950 GB, three at a time, straight from the download; only the chosen frames are kept). If the session
ends, run all again: finished videos are kept. Notebook 52 (or 53b) must have been run: this uses its
`natural_pairs/colon` folder.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 6' in doc, 'Amendment 6 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
NP = f'{DRIVE}/natural_pairs'
COLON, CT = f'{NP}/colon', f'{NP}/colon_train'
RAW = f'{WORK}/raw/natural_pairs'
os.environ['NP_ARCHIVES'] = f'{RAW}/archives'   # video archives (up to 44 GB each) go to local disk, not Drive
os.makedirs(RAW, exist_ok=True)
for need in ('selection.jsonl', 'views_natural_colon.jsonl', 'video_info.csv'):
    assert os.path.exists(f'{COLON}/{need}'), f'{COLON}/{need} is missing: run notebook 52 (or 53b) first'
import shutil
print(f'free local disk: {shutil.disk_usage(WORK).free / 2 ** 30:.0f} GB (an archive is written to disk only if reading it from the download fails)')
WORKERS = 3                                      # videos read at the same time
"""),
        md("## 1. Training frames and context frames from all 60 videos (resumes video by video)"),
        code(r"""
sh(f'python scripts/natural_pairs.py colon-train --r9 {COLON} --out {CT} --workers {WORKERS}')
"""),
        md("## 2. What was built"),
        code(r"""
print(open(f'{CT}/report_train.txt').read())
import collections
rows = [json.loads(l) for l in open(f'{CT}/videos.jsonl')]
stats = collections.Counter()
for r in rows:
    stats.update(r['stats'])
print(dict(stats))
print('by centre (training frames):', dict(collections.Counter(v['meta']['video'].split('-')[0] for r in rows for v in r['train'])))
small = [v for r in rows for v in r['train'] if v['lesion_box'] and (v['lesion_box'][2] - v['lesion_box'][0]) * (v['lesion_box'][3] - v['lesion_box'][1]) < 20000]
print('polyp frames with a polyp under 2% of the frame:', len(small))
print('\nData ready. Next: notebook 54b (training and tests) on an A100.')
"""),
        code(r"""
print('all done; releasing the runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb54b_v5_train() -> list[dict]:
    """Notebook 54b: R16 (Amendment 6), MedScope-v5 = the v4.2 stage 3 with natural pairs; cross-validated on R9."""
    c51 = nb51_v42()
    siim_data = next(c for c in c51 if "MANUAL =" in "".join(c["source"]))
    siim_build = next(c for c in c51 if "prepare_siim_train.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 54b: v5, natural pairs in training (review check R16, Amendment 6)

Run notebook 54a first. This one follows `docs/REVIEW_EXPERIMENTS.md`, Amendment 6, fixed before any v5 model was
trained:

1. **Four trainings**, each the v4.2 stage 3 again (same data, options, seed) plus real colonoscopy pairs:
   three fold models (each leaves out a third of the REAL-Colon videos) and MedScope-v5 (all videos).
2. **Guard** on validation images, before any test result of v5.
3. **The R9 pairs again**: each of the 103 pairs is answered by the fold model that never saw its video, and compared
   with the stored answers of the three flagships (the rule of Amendment 6). Also: correct boxes, and the
   context-matched lesion-free frames (new API calls on those frames only, about $10).
4. **MedScope-v5 on every earlier test**, against v4 and v4.2.

One run, nothing tuned, every result reported. MedScope-4B (v4) stays the pre-registered model and its R9 result
stays as reported.

**Needs:** an A100 (40 GB: about 12-13 hours; 80 GB or a G4: about 8 hours, two trainings at a time). Every step
resumes. Secrets: `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`; the SIIM-ACR `archive.zip` in
`MyDrive/medscope/siim/` (as for notebook 51). Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U kaggle pydicom openai anthropic google-genai"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 6' in doc, 'Amendment 6 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
for k in ('KAGGLE_USERNAME', 'KAGGLE_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY'):
    if secret(k):
        os.environ[k] = secret(k)
import torch, subprocess, shutil
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 35:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > A100 (or G4), then run all again.')
PAR = 2 if GPU_GB >= 70 else 1
BATCH = 24 if GPU_GB >= 38 else 8
def run_par(cmds):
    if PAR == 1 or len(cmds) <= 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
BASE = 'Qwen/Qwen3.5-4B'
NP = f'{DRIVE}/natural_pairs'
COLON, CT = f'{NP}/colon', f'{NP}/colon_train'
COLON_VIEWS = f'{COLON}/views_natural_colon.jsonl'
CTX, CTX_PAIRS = f'{CT}/views_context_colon.jsonl', f'{CT}/views_contextpairs_colon.jsonl'
FOLDS = (0, 1, 2)
for need in [COLON_VIEWS, CTX, CTX_PAIRS, f'{CT}/views_train_all.jsonl'] + [f'{CT}/views_{w}_fold{k}.jsonl' for k in FOLDS for w in ('train', 'test')]:
    assert os.path.exists(need), f'{need} is missing: run notebook 54a first'
S2 = f'{ADAPTERS}/v42_s2/final'
assert os.path.exists(f'{S2}/adapter_config.json'), 'the v4.2 stage-2 adapter (adapters/v42_s2) is missing: it comes from notebook 51'
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V42 = f'{ADAPTERS}/v42_s3/final'
for run in ('np_v4_colon', 'np_base_colon', 'np_gemini_colon', 'np_claudeopus_colon', 'np_gpt6astra_colon', 'v4_s3_val'):
    assert os.path.exists(f'{RESULTS}/{run}/summary.json'), f'{RESULTS}/{run} is missing (R9: notebook 52/53b; validation: notebook 23)'
print(open(f'{CT}/report_train.txt').read())
print('GPU', round(GPU_GB), 'GB | trainings at a time:', PAR)
"""),
        md("## 1. The SIIM patients of v4.2 (same cells as notebook 51; about 20-30 minutes in a new session)"),
        siim_data, siim_build,
        md("## 2. Stage 3, four times: three fold models and MedScope-v5 (about 2-2.5 hours each; resumes)"),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
S3 = f'@S3@'
ARMS = [(f'v5_f{k}_s3', f'{CT}/views_train_fold{k}.jsonl') for k in FOLDS] + [('v5_s3', f'{CT}/views_train_all.jsonl')]
cmds = [f'python scripts/train_sft.py --model {BASE} --init {S2} {S3} --extra-views {SIIM_TRAIN} {views} --out {ADAPTERS}/{name}'
        for name, views in ARMS if not os.path.exists(f'{ADAPTERS}/{name}/final/adapter_config.json')]
run_par(cmds)
V5 = f'{ADAPTERS}/v5_s3/final'
for name, _ in ARMS:
    assert os.path.exists(f'{ADAPTERS}/{name}/final/adapter_config.json'), f'{name} did not finish: run all again'
""".replace('@S3@', s3)),
        md("## 3. Guard on validation images (before any test result of MedScope-v5)"),
        code(r"""
sh(f'python scripts/evaluate.py --model {BASE} --adapter {V5} --views {VAL_V4} {VAL_NEG_V4} --out {RESULTS}/v5_val --name medscope-v5 --split validation --batch-size {BATCH}')
m = lambda run, k: json.load(open(f'{RESULTS}/{run}/summary.json'))['metrics'][k]['value']
U5, U4 = m('v5_val', 'net_utility'), m('v4_s3_val', 'net_utility')
H5, H4 = m('v5_val', 'natural_hallucination_rate'), m('v4_s3_val', 'natural_hallucination_rate')
passed = U5 >= U4 - 0.02 and H5 <= H4 + 0.02
GUARD = (f'validation net utility {U5:.3f} (v4 {U4:.3f}; limit >= {U4 - 0.02:.3f}), lesion-free claims {H5:.1%} '
         f'(v4 {H4:.1%}; limit <= {H4 + 0.02:.1%}): ' + ('PASSED' if passed else 'NOT PASSED'))
json.dump({'adapter': V5, 'passed': passed, 'rule': GUARD}, open(f'{ADAPTERS}/v5_choice.json', 'w'), indent=1)
print(GUARD)
"""),
        md("""## 4. The R9 pairs: each answered by the fold model that never saw its video

The context frames are also run here: by the fold models (with their fold's pairs), by v4, v4.2 and the base model,
and by the three flagships over the API (these 103 lesion-free frames only)."""),
        code(r"""
API = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
missing = [m for _, p, m in API if not os.environ.get({'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}[p])]
if missing:
    raise SystemExit(f'API key missing for {missing}: add the secret (notebook access on) and rerun this cell.')
procs = [subprocess.Popen(f'python scripts/evaluate.py --api {p} --model {m} --views {CTX} --out {RESULTS}/np_{t}_colonctx '
                          f'--name {m}-context --split natural_colon_context --batch-size 8 > {NP}/log_{t}_colonctx.txt 2>&1',
                          shell=True, cwd='/content/medscope') for t, p, m in API]
for k in FOLDS:
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/v5_f{k}_s3/final --views {CT}/views_test_fold{k}.jsonl '
       f'--out {RESULTS}/np_v5f{k}_colon --name v5-fold{k}-natural --split natural_colon_fold{k} --batch-size {BATCH}')
for tag, adapter in [('v4', FINAL), ('v42', V42), ('base', '')]:
    a = f'--adapter {adapter}' if adapter else ''
    sh(f'python scripts/evaluate.py --model {BASE} {a} --views {CTX} --out {RESULTS}/np_{tag}_colonctx --name {tag}-context --split natural_colon_context --batch-size {BATCH}')
for p in procs:
    p.wait()
for t, _, _ in API:
    print(t, open(f'{NP}/log_{t}_colonctx.txt').read()[-400:])
    assert os.path.exists(f'{RESULTS}/np_{t}_colonctx/summary.json'), f'{t}: the API run did not finish (see its log above); rerun this cell'
"""),
        code(r"""
CV = '+'.join(f'{RESULTS}/np_v5f{k}_colon' for k in FOLDS)
OTHERS = [('v4', 'MedScope-4B'), ('v42', 'MedScope-v4.2'), ('base', 'Qwen3.5-4B'), ('gemini', 'gemini-4-argon'),
          ('claudeopus', 'claude-opus-5-5'), ('gpt6astra', 'gpt-6-astra')]
RUNS = f'MedScope-v5-CV={CV} ' + ' '.join(f'{n}={RESULTS}/np_{t}_colon' for t, n in OTHERS)
RUNS_CTX = f'MedScope-v5-CV={CV} ' + ' '.join(f'{n}={RESULTS}/np_{t}_colon+{RESULTS}/np_{t}_colonctx' for t, n in OTHERS)
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {RUNS} --ref MedScope-v5-CV --by cohort --boxes --out {NP}/natural_colon_v5.md')
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {RUNS} --ref MedScope-v5-CV --by fold --out {NP}/natural_colon_v5_folds.md')
sh(f'python scripts/natural_pairs.py score --views {CTX_PAIRS} --runs {RUNS_CTX} --ref MedScope-v5-CV --by cohort --out {NP}/natural_colon_v5_context.md')
for f in ('natural_colon_v5', 'natural_colon_v5_folds', 'natural_colon_v5_context'):
    shutil.copy(f'{NP}/{f}.md', f'{RESULTS}/r16_{f}.md')
"""),
        md("## 5. MedScope-v5 on every earlier test, against v4 and v4.2 (about 2.5 hours)"),
        code(r"""
SIIM_TEST = f'{ST}/test/views/views_clean.jsonl {ST}/test/negatives.jsonl'
SETS = {'test': f'{TEST_VIEWS} {TEST_NEG}', 'ext': EXT_VIEWS, 'fresh': FRESH, 'ext2': EXT2, 'siimte': SIIM_TEST, 'vqa': VQA_VIEWS}
for split, views in SETS.items():
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {V5} --views {views} --out {RESULTS}/v5_{split} --name medscope-v5 --split {split} --batch-size {BATCH}')
e5, e4 = m('v5_test', 'esg'), m('v4_final_test', 'esg')
TRADE = (f'main-test ESG: v5 {e5:.3f}, v4 {e4:.3f} (difference {e5 - e4:+.3f}; more than 0.05 below v4 is reported as a '
         f'trade of counterfactual discipline for sensitivity): ' + ('TRADE' if e5 < e4 - 0.05 else 'no trade'))
print(TRADE)
"""),
        publish("MedScope report - 54b v5 natural pairs in training (R16)", """
    ('What v5 is', 'The v4.2 stage 3 again (same data, options, seed) with real REAL-Colon pairs added to training. Three fold models answer the R9 pairs of the videos they never saw; MedScope-v5 (all videos) is tested on every other set. Post hoc: designed after the R9 result. MedScope-4B (v4) stays the pre-registered model and its R9 result stays as reported.'),
    ('Training frames', read_text(f'{CT}/report_train.txt')),
    ('Guard, fixed before any v5 test result', GUARD),
    ('R9 pairs, cross-validated v5 against the stored answers (primary; rule in Amendment 6)', read_text(f'{NP}/natural_colon_v5.md')),
    ('By fold', read_text(f'{NP}/natural_colon_v5_folds.md')),
    ('Context-matched lesion-free frames (secondary, descriptive)', read_text(f'{NP}/natural_colon_v5_context.md')),
    ('Counterfactual discipline', TRADE),
    ('Main test: v5 vs v4 and v4.2 (paired)', significance_table(RESULTS, 'v5_test', ['v4_final_test', 'v42_test'])),
    ('External centres: v5 vs v4 and v4.2', significance_table(RESULTS, 'v5_ext', ['v4_final_ext', 'v42_ext'])),
    ('Fresh internal: v5 vs v4 and v4.2', significance_table(RESULTS, 'v5_fresh', ['v4_final_fresh', 'v42_fresh'])),
    ('Fresh external: v5 vs v4 and v4.2', significance_table(RESULTS, 'v5_ext2', ['v4_final_ext2', 'v42_ext2'])),
    ('New SIIM patients: v5 vs v4.2 and v4', significance_table(RESULTS, 'v5_siimte', ['v42_siimte', 'v4_final_siimte_r8'])),
    ('By source', by_dataset(RESULTS, ['v5_test', 'v4_final_test', 'v5_ext2', 'v4_final_ext2'])),
    ('Standard VQA', vqa_table(RESULTS, ['v5_vqa', 'v42_vqa', 'v4_final_vqa'])),
"""),
        code(r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


def nb54p_peek() -> list[dict]:
    """Notebook 54p: interim look at the two finished fold models on their own R9 pairs (separate output folders)."""
    return [md("""
# MedScope 54p: interim look - fold models 0 and 1 on their own R9 pairs

Notebook 54b is still training (fold 2 and MedScope-v5). Folds 0 and 1 are finished, so this runs them on the R9
pairs of the videos they never saw (73 of 103 pairs) and compares with the stored answers of the other models.

This is an interim look only: the reported result is the one notebook 54b computes over all 103 pairs, and nothing in
54b can change after this (one run, nothing tuned). Results go to separate folders (`peek_*`), never into 54b's.

**Needs:** any GPU (L4 is enough), in a **second** Colab session; leave 54b running. About 20-30 minutes.
""" + SECRETS_NOTE),
        code(SETUP), code(GPU_STACK),
        code(r"""
BASE = 'Qwen/Qwen3.5-4B'
NP = f'{DRIVE}/natural_pairs'
COLON, CT = f'{NP}/colon', f'{NP}/colon_train'
for k in (0, 1):
    assert os.path.exists(f'{ADAPTERS}/v5_f{k}_s3/final/adapter_config.json'), f'fold {k} has not finished training yet'
import torch
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 >= 38 else 8
for k in (0, 1):
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/v5_f{k}_s3/final --views {CT}/views_test_fold{k}.jsonl '
       f'--out {RESULTS}/peek_v5f{k}_colon --name v5-fold{k}-peek --split natural_colon_fold{k}_peek --batch-size {BATCH}')
OTHERS = [('v4', 'MedScope-4B'), ('v42', 'MedScope-v4.2'), ('base', 'Qwen3.5-4B'), ('gemini', 'gemini-4-argon'),
          ('claudeopus', 'claude-opus-5-5'), ('gpt6astra', 'gpt-6-astra')]
RUNS = f'v5-folds-0-1={RESULTS}/peek_v5f0_colon+{RESULTS}/peek_v5f1_colon ' + ' '.join(f'{n}={RESULTS}/np_{t}_colon' for t, n in OTHERS)
sh(f'python scripts/natural_pairs.py score --views {COLON}/views_natural_colon.jsonl --runs {RUNS} --ref v5-folds-0-1 --by fold --boxes --out {RESULTS}/peek_v5_folds01.md')
"""),
        code(r"""
print('done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""),
    ]


R7_CONFIG = r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 7' in doc, 'Amendment 7 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
for k in ('KAGGLE_USERNAME', 'KAGGLE_KEY', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(k):
        os.environ[k] = secret(k)
import torch, subprocess, shutil
import numpy as np
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < @MIN_GB@:
    raise SystemExit('This GPU is too small. Runtime > Change runtime type > @GPU_NAME@, then run all again.')
PAR = 4 if GPU_GB >= 90 else 2 if GPU_GB >= 70 else 1      # jobs at a time: a 96 GB G4 holds four (about 12-18 GB each)
BATCH = 24 if GPU_GB >= 38 else 8
def run_par(cmds):
    if PAR == 1 or len(cmds) <= 1:
        for cmd in cmds:
            sh(cmd)
    else:
        with ThreadPoolExecutor(PAR) as ex:
            list(ex.map(sh, cmds))
BASE = 'Qwen/Qwen3.5-4B'
NP = f'{DRIVE}/natural_pairs'
COLON, CT = f'{NP}/colon', f'{NP}/colon_train'
COLON_VIEWS = f'{COLON}/views_natural_colon.jsonl'
CTX, CTX_PAIRS = f'{CT}/views_context_colon.jsonl', f'{CT}/views_contextpairs_colon.jsonl'
FOLDS = (0, 1, 2)
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
OTHERS = [('v4', 'MedScope-4B'), ('v42', 'MedScope-v4.2'), ('base', 'Qwen3.5-4B'), ('gemini', 'gemini-4-argon'),
          ('claudeopus', 'claude-opus-5-5'), ('gpt6astra', 'gpt-6-astra')]
m = lambda run, k: json.load(open(f'{RESULTS}/{run}/summary.json'))['metrics'][k]['value']
print('GPU', round(GPU_GB), 'GB | trainings at a time:', PAR)
"""

DONE_CELL = r"""
print('all done; releasing the GPU runtime')
from google.colab import runtime
runtime.unassign()
"""


def r7_config(min_gb: int, gpu_name: str) -> str:
    return R7_CONFIG.replace('@MIN_GB@', str(min_gb)).replace('@GPU_NAME@', gpu_name)


def nb55a_review7_checks() -> list[dict]:
    """Notebook 55a: R20 (question type, stored answers) and R19 (image-blind control), Amendment 7."""
    return [md("""
# MedScope 55a: results by question type (R20) and the image-blind control (R19)

Two checks an independent review of manuscript v5 asked for (`docs/REVIEW_EXPERIMENTS.md`, Amendment 7, fixed before
this ran):

1. **R20, question type.** The stored main-test answers again, split by whether the question names a finding
   ("Is there a polyp?") or is generic ("Is there an abnormality?"). Nothing is run; a few seconds.
2. **R19, image-blind control.** Every lesion case's question is asked of a blank grey image and of a lesion-free
   image of another imaging type: 9 frontier models over the API (about $40-60), MedScope-4B and the base model here.

**Needs:** any GPU (a T4 is enough); about 40-60 minutes. Secrets: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`,
`GEMINI_API_KEY`. Every step resumes. Run all; nothing to set.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U openai anthropic google-genai"), code(RESTORE_ALL),
        code(r7_config(12, 'T4 (or better)') + "\nFRONTIER = " + repr(FRONTIER) + "\n"),
        md("## 1. R20: the main results by question type (stored answers only)"),
        code(r"""
RUNS20 = 'MedScope-4B=v4_final_test ' + ' '.join(f'{mid}={run}' for run, _, mid in FRONTIER) + ' Qwen3.5-4B=v2_base_qwen35_test'
sh(f'python scripts/question_type.py --views {TEST_VIEWS} {TEST_NEG} --results {RESULTS} --runs {RUNS20} --ref MedScope-4B --out {RESULTS}/r20_question_type.md')
"""),
        md("## 2. R19: the same questions on a blank image and on an image of another imaging type"),
        code(r"""
BL = f'{DRIVE}/blind'
BLIND = f'{BL}/views_blind.jsonl'
if not os.path.exists(BLIND):
    sh(f'python scripts/blind_views.py build --views {TEST_VIEWS} --negatives {TEST_NEG} --out {BL}')
KEY = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
missing = sorted({p for _, p, _ in FRONTIER if not os.environ.get(KEY[p])})
if missing:
    raise SystemExit(f'API key missing for {missing}: add the secret (notebook access on) and rerun this cell.')
tag = lambda run: run.replace('v2_', '').replace('_test', '')
def provider_runs(provider):          # one provider's three models one after another; the providers side by side
    for run, p, mid in FRONTIER:
        out = f'{RESULTS}/blind_{tag(run)}'
        if p == provider and not os.path.exists(f'{out}/summary.json'):
            subprocess.run(f'python scripts/evaluate.py --api {p} --model {mid} --views {BLIND} --out {out} --name {mid}-blind '
                           f'--split blind --batch-size 8 > {BL}/log_{tag(run)}.txt 2>&1', shell=True, cwd='/content/medscope')
with ThreadPoolExecutor(3) as ex:
    waiting = [ex.submit(provider_runs, p) for p in ('openai', 'anthropic', 'gemini')]
    for tg, adapter in [('v4', FINAL), ('base', '')]:
        a = f'--adapter {adapter}' if adapter else ''
        sh(f'python scripts/evaluate.py --model {BASE} {a} --views {BLIND} --out {RESULTS}/blind_{tg} --name {tg}-blind --split blind --batch-size {BATCH}')
    for w in waiting:
        w.result()
for run, _, mid in FRONTIER:
    assert os.path.exists(f'{RESULTS}/blind_{tag(run)}/summary.json'), f'{mid}: the API run did not finish (see {BL}/log_{tag(run)}.txt); rerun this cell'
RUNS19 = ('MedScope-4B=blind_v4:v4_final_test Qwen3.5-4B=blind_base:v2_base_qwen35_test '
          + ' '.join(f'{mid}=blind_{tag(run)}:{run}' for run, _, mid in FRONTIER))
sh(f'python scripts/blind_views.py report --views {BLIND} --results {RESULTS} --runs {RUNS19} --out {RESULTS}/r19_image_blind.md')
"""),
        publish("MedScope report - 55a question type and image-blind control (R20, R19)", """
    ('R20: main results by question type (stored answers; rule in Amendment 7)', read_text(f'{RESULTS}/r20_question_type.md')),
    ('R19: image-blind control (rule in Amendment 7)', read_text(f'{RESULTS}/r19_image_blind.md')),
"""),
        code(DONE_CELL),
    ]


def nb55b_loco() -> list[dict]:
    """Notebook 55b: R18 (Amendment 7), the v5 recipe with every video of one centre left out, four times."""
    c51 = nb51_v42()
    siim_data = next(c for c in c51 if "MANUAL =" in "".join(c["source"]))
    siim_build = next(c for c in c51 if "prepare_siim_train.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 55b: v5 with no centre shared (review check R18, Amendment 7)

The independent review's main doubt about v5: its fold models were trained on other patients of the **same four
centres**. This trains the v5 recipe four more times, each without every video of one centre, and has each of the 103
natural pairs answered by the model that never saw its centre. Same training frames as notebook 54a (nothing is
redrawn), same rule as before against the stored answers of the three flagships. One run, nothing tuned, every result
reported.

**Needs:** notebooks 54a and 54b done. An A100 (40 GB: about 10-11 hours; 80 GB: about 6 hours, two trainings at a
time). Every step resumes. Secrets and the SIIM-ACR `archive.zip` as for notebook 54b. No API calls. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U kaggle pydicom"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r7_config(35, 'A100 (or G4)') + r"""
assert os.path.exists(f'{CT}/videos.jsonl'), f'{CT}/videos.jsonl is missing: run notebook 54a first'
sh(f'python scripts/natural_pairs.py colon-loco --r9 {COLON_VIEWS} --dir {CT}')
CENTRES = ('001', '002', '003', '004')
S2 = f'{ADAPTERS}/v42_s2/final'
assert os.path.exists(f'{S2}/adapter_config.json'), 'the v4.2 stage-2 adapter (adapters/v42_s2) is missing: it comes from notebook 51'
for run in [f'np_{t}_colon' for t, _ in OTHERS] + [f'np_{t}_colonctx' for t, _ in OTHERS] + [f'np_v5f{k}_colon' for k in FOLDS]:
    assert os.path.exists(f'{RESULTS}/{run}/summary.json'), f'{RESULTS}/{run} is missing: it comes from notebooks 52/53b and 54b'
"""),
        md("## 1. The SIIM patients of v4.2 (same cells as notebook 51; about 20-30 minutes in a new session)"),
        siim_data, siim_build,
        md("## 2. Stage 3, four times, each without one centre (about 2-2.5 hours each; resumes)"),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
S3 = f'@S3@'
cmds = [f'python scripts/train_sft.py --model {BASE} --init {S2} {S3} --extra-views {SIIM_TRAIN} {CT}/views_train_loco{c}.jsonl --out {ADAPTERS}/v5_loco{c}_s3'
        for c in CENTRES if not os.path.exists(f'{ADAPTERS}/v5_loco{c}_s3/final/adapter_config.json')]
run_par(cmds)
for c in CENTRES:
    assert os.path.exists(f'{ADAPTERS}/v5_loco{c}_s3/final/adapter_config.json'), f'v5_loco{c}_s3 did not finish: run all again'
""".replace('@S3@', s3)),
        md("## 3. Each natural pair answered by the model that never saw its centre"),
        code(r"""
for c in CENTRES:
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/v5_loco{c}_s3/final --views {CT}/views_test_loco{c}.jsonl '
       f'--out {RESULTS}/np_v5loco{c}_colon --name v5-loco{c}-natural --split natural_colon_loco{c} --batch-size {BATCH}')
LOCO = '+'.join(f'{RESULTS}/np_v5loco{c}_colon' for c in CENTRES)
CV = '+'.join(f'{RESULTS}/np_v5f{k}_colon' for k in FOLDS)
RUNS = f'MedScope-v5-LOCO={LOCO} MedScope-v5-CV={CV} ' + ' '.join(f'{n}={RESULTS}/np_{t}_colon' for t, n in OTHERS)
RUNS_CTX = f'MedScope-v5-LOCO={LOCO} MedScope-v5-CV={CV} ' + ' '.join(f'{n}={RESULTS}/np_{t}_colon+{RESULTS}/np_{t}_colonctx' for t, n in OTHERS)
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {RUNS} --ref MedScope-v5-LOCO --by cohort --boxes --out {NP}/natural_colon_loco.md')
sh(f'python scripts/natural_pairs.py score --views {CTX_PAIRS} --runs {RUNS_CTX} --ref MedScope-v5-LOCO --by cohort --out {NP}/natural_colon_loco_context.md')
for f in ('natural_colon_loco', 'natural_colon_loco_context'):
    shutil.copy(f'{NP}/{f}.md', f'{RESULTS}/r18_{f}.md')
"""),
        publish("MedScope report - 55b v5 leave-one-centre-out (R18)", """
    ('What this is', 'The v5 recipe of Amendment 6 trained four times, each without every video of one REAL-Colon centre; each of the 103 natural pairs is answered by the model that never saw its centre. Rule of Amendments 4, 6 and 7: above every flagship with the interval above zero, the advantage carries over to unseen centres; above none, it does not; otherwise mixed. The same 103 pairs are used a third time; the flagships are used as they are.'),
    ('Training frames by held-out centre', read_text(f'{CT}/report_loco.txt')),
    ('Natural pairs, leave-one-centre-out v5 against the stored answers (primary)', read_text(f'{NP}/natural_colon_loco.md')),
    ('Context-matched lesion-free frames (secondary, descriptive)', read_text(f'{NP}/natural_colon_loco_context.md')),
"""),
        code(DONE_CELL),
    ]


def nb55c_factorial() -> list[dict]:
    """Notebook 55c: R17 (Amendment 7), counterfactual views x natural pairs at stage 1."""
    cont = "--subsample 5000 --lr 5e-5 --mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5"
    return [md("""
# MedScope 55c: counterfactual views x natural pairs (review check R17, Amendment 7)

Both reviewers asked what each ingredient contributes. Four stage-1 models answer the 103 natural pairs:

| | without natural pairs | with natural pairs (new; three folds each) |
| --- | --- | --- |
| **without counterfactual views** | `v4q_nocf_s0` (exists) | natural-only |
| **with counterfactual views** | `v4_s1`, the stage-1 recipe (exists) | CF-and-natural |

The two new arms continue the existing models in the same way (5,000 replayed views of the arm's own training set
plus the fold's natural frames). Primary: natural ESG of CF-and-natural minus natural-only. One run, nothing tuned.

**Needs:** notebooks 25 (the two stage-1 adapters) and 54a done. An A100 (40 GB: about 12 hours; 80 GB: about 7
hours). Every step resumes. No API calls. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code(RESTORE_ALL), code(RESTORE_V4),
        code(r7_config(35, 'A100 (or G4)') + r"""
A, B = f'{ADAPTERS}/v4q_nocf_s0/final', f'{ADAPTERS}/v4_s1/final'
for path in (A, B):
    assert os.path.exists(f'{path}/adapter_config.json'), f'{path} is missing: the stage-1 adapters come from notebooks 23 and 25'
for k in FOLDS:
    for w in ('train', 'test'):
        assert os.path.exists(f'{CT}/views_{w}_fold{k}.jsonl'), f'fold {k} files are missing: run notebook 54a first'
for run in ('v4q_nocf_s0_test', 'v4q_cf_s0_test'):
    assert os.path.exists(f'{RESULTS}/{run}/summary.json'), f'{RESULTS}/{run} is missing (notebook 25)'
"""),
        md("## 1. The two existing stage-1 models on the 103 natural pairs (inference only)"),
        code(r"""
for tag, adapter in [('s1nocf', A), ('s1cf', B)]:
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {adapter} --views {COLON_VIEWS} --out {RESULTS}/np_{tag}_colon --name {tag}-natural --split natural_colon --batch-size {BATCH}')
"""),
        md("## 2. Both continued with natural frames, three folds each (six trainings; resumes)"),
        code(r"""
CONT = '@CONT@'
cmds = []
for k in FOLDS:
    arms = [(f'r17_nocf_np_f{k}', A, f'--views {TRAIN_V4_BASE} --negatives {TRAIN_NEG_V4} --kinds original natural_negative degraded'),
            (f'r17_cf_np_f{k}', B, f'--views {TRAIN_V4} --negatives {TRAIN_NEG_V4}')]
    for name, init, views in arms:
        if not os.path.exists(f'{ADAPTERS}/{name}/final/adapter_config.json'):
            cmds.append(f'python scripts/train_sft.py --model {BASE} --init {init} {views} {CONT} --extra-views {CT}/views_train_fold{k}.jsonl --out {ADAPTERS}/{name}')
run_par(cmds)
for k in FOLDS:
    for arm in ('nocf', 'cf'):
        assert os.path.exists(f'{ADAPTERS}/r17_{arm}_np_f{k}/final/adapter_config.json'), f'r17_{arm}_np_f{k} did not finish: run all again'
""".replace('@CONT@', cont)),
        md("## 3. The natural pairs, each answered by a model that never saw its video; the main test for fold 0"),
        code(r"""
cmds = [f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/r17_{arm}_np_f{k}/final --views {CT}/views_test_fold{k}.jsonl '
        f'--out {RESULTS}/np_r17{arm}_f{k}_colon --name r17-{arm}-fold{k} --split natural_colon_fold{k} --batch-size {BATCH}'
        for k in FOLDS for arm in ('nocf', 'cf') if not os.path.exists(f'{RESULTS}/np_r17{arm}_f{k}_colon/summary.json')]
cmds += [f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/r17_{arm}_np_f0/final --views {TEST_VIEWS} {TEST_NEG} '
         f'--out {RESULTS}/r17_{arm}_np_f0_test --name r17-{arm}-fold0 --split test --batch-size {BATCH}'
         for arm in ('nocf', 'cf') if not os.path.exists(f'{RESULTS}/r17_{arm}_np_f0_test/summary.json')]
run_par(cmds)
C = '+'.join(f'{RESULTS}/np_r17nocf_f{k}_colon' for k in FOLDS)
D = '+'.join(f'{RESULTS}/np_r17cf_f{k}_colon' for k in FOLDS)
ARMS = {'CF-and-natural': D, 'natural-only': C, 'CF-only': f'{RESULTS}/np_s1cf_colon', 'neither': f'{RESULTS}/np_s1nocf_colon'}
FLAG = ' '.join(f'{n}={RESULTS}/np_{t}_colon' for t, n in OTHERS if t in ('gemini', 'claudeopus', 'gpt6astra'))
RUNS = ' '.join(f'{n}={d}' for n, d in ARMS.items())
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {RUNS} {FLAG} --ref CF-and-natural --by fold --boxes --out {RESULTS}/r17_factorial.md')
sh(f"python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs natural-only={C} neither={ARMS['neither']} --ref natural-only --by fold --out {RESULTS}/r17_natural_only_vs_neither.md")
import sys
sys.path.insert(0, '/content/medscope/scripts')
from pathlib import Path
from natural_pairs import pooled_rows
from medscope.eval.runner import read_jsonl
R9 = {v['view_id'] for v in read_jsonl(Path(COLON_VIEWS))}
lines = ['| Arm | Polyp-free frames: polyp claimed | asks for a better image | Polyp frames: no tool call |', '| --- | --- | --- | --- |']
for n, d in ARMS.items():
    rows = pooled_rows(d)
    free = [r for r in rows if r['view_id'] in R9 and r['kind'] == 'natural_negative']
    pos = [r for r in rows if r['view_id'] in R9 and r['kind'] == 'original']
    lines.append(f"| {n} | {sum(r['action'] == 'answer' and not r.get('correct') for r in free)} of {len(free)} | "
                 f"{sum(r['action'] == 'clarify' for r in free)} | {sum(int(r.get('tool_calls') or 0) == 0 for r in pos)} of {len(pos)} |")
CLAIMS = '\n'.join(lines)
print(CLAIMS)
"""),
        publish("MedScope report - 55c counterfactual views x natural pairs (R17)", """
    ('What this is', 'Four stage-1 models (seed 0) on the 103 natural pairs: without and with counterfactual views, each without and with natural pairs in training. The two arms with natural pairs continue the existing stage-1 adapters in the same way and are cross-validated over videos. Primary (Amendment 7): natural ESG of CF-and-natural minus natural-only; interval above zero = counterfactual views add on unedited images beyond natural pairs; interval includes zero = not shown.'),
    ('Natural pairs: CF-and-natural against the other three arms and the flagships (differences are CF-and-natural minus the model)', read_text(f'{RESULTS}/r17_factorial.md')),
    ('What natural pairs add without counterfactual views: natural-only minus neither', read_text(f'{RESULTS}/r17_natural_only_vs_neither.md')),
    ('Claims on the 103 polyp-free frames, and looking (counts)', CLAIMS),
    ('Main test, fold-0 models: CF-and-natural against natural-only and the two existing stage-1 models (paired)', significance_table(RESULTS, 'r17_cf_np_f0_test', ['r17_nocf_np_f0_test', 'v4q_cf_s0_test', 'v4q_nocf_s0_test'])),
"""),
        code(DONE_CELL),
    ]


def nb56_look() -> list[dict]:
    """Notebook 56: R21 (Amendment 7), rewarding the look: look-first training and a GRPO process reward (pilot)."""
    c51 = nb51_v42()
    siim_data = next(c for c in c51 if "MANUAL =" in "".join(c["source"]))
    siim_build = next(c for c in c51 if "prepare_siim_train.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 56: rewarding the look (review check R21, Amendment 7; a suggestion of Sonali Sharma)

On real polyp frames MedScope-4B answers "absent" without a tool call on 53 of 103, and finds 31 of the 42 it zooms
on: it decides before it looks. Sonali Sharma (CheXthought) suggested rewarding the inspection of the relevant region,
not only the answer. Three one-seed arms on fold 0 (so fold 0's 38 natural pairs are unseen by all of them):

- **L1, look-first training:** fold 0's v5 stage 3 again, with inspection made the rule in the training trajectories.
- **L2, process reward:** GRPO from the fold-0 v5 model; the reward adds 0.5 for a zoom that covers the lesion box or
  the erased site and 0.25 for inspecting a lesion-free image before denying it.
- **L0, control:** the same GRPO run with the usual reward only.

The go signal is fixed in Amendment 7. This is a pilot: a go leads to a three-fold run; a no go is reported.

**Needs:** notebooks 54a and 54b done. An A100 (about 8-12 hours). Every step resumes. Secrets and the SIIM-ACR
`archive.zip` as for notebook 54b. No API calls. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U kaggle pydicom"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4),
        code(r7_config(35, 'A100 (or G4)') + r"""
S2, V5F0 = f'{ADAPTERS}/v42_s2/final', f'{ADAPTERS}/v5_f0_s3/final'
for path in (S2, V5F0):
    assert os.path.exists(f'{path}/adapter_config.json'), f'{path} is missing (notebooks 51 and 54b)'
assert os.path.exists(f'{RESULTS}/np_v5f0_colon/summary.json'), 'the fold-0 run of notebook 54b (np_v5f0_colon) is missing'
"""),
        md("## 1. The SIIM patients of v4.2 (same cells as notebook 51)"),
        siim_data, siim_build,
        md("## 2. L1: fold 0's stage 3 again with look-first trajectories (about 2.5 hours)"),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
S3 = f'@S3@'
L1 = f'{ADAPTERS}/r21_lookfirst_f0'
cmds = []
if not os.path.exists(f'{L1}/final/adapter_config.json'):
    cmds.append(f'python scripts/train_sft.py --model {BASE} --init {S2} {S3} --look-first 0.8 --extra-views {SIIM_TRAIN} {CT}/views_train_fold0.jsonl --out {L1}')
""".replace('@S3@', s3)),
        md("## 3. L2 and L0: GRPO from the fold-0 v5 model, with and without the process reward (settings of pilot 39b); the three trainings of sections 2-3 run side by side (two at a time on 70 GB and up, four on 90 GB and up)"),
        code(r"""
DRAW = 12 if GPU_GB >= 70 else 4
for name, extra in (('r21_grpo_look_f0', '--look-bonus'), ('r21_grpo_plain_f0', '')):
    out = f'{ADAPTERS}/{name}'
    if not os.path.exists(f'{out}/final/adapter_config.json'):
        cmds.append(f'python scripts/train_grpo.py --model {BASE} --init {V5F0} --views {TRAIN_V4_BASE} {V4}/train_tp/views.jsonl {CT}/views_train_fold0.jsonl '
                    f'--negatives {TRAIN_NEG_V4} --negative-share 0.2 --exclude-prefix lgg --steps 150 --views-per-step 4 --max-draws 12 '
                    f'--draw-batch {DRAW} --group-size 4 --lr 1e-5 --beta 0.05 --seed 0 --save-every 10 {extra} --out {out}')
run_par(cmds)
for name in ('r21_lookfirst_f0', 'r21_grpo_look_f0', 'r21_grpo_plain_f0'):
    assert os.path.exists(f'{ADAPTERS}/{name}/final/adapter_config.json'), f'{name} did not finish: run all again'
"""),
        md("## 4. Fold 0's 38 natural pairs and the validation guard; the go signal of Amendment 7"),
        code(r"""
ARMS = [('L1 look-first training', 'r21_lookfirst_f0', 'l1'), ('L2 GRPO + process reward', 'r21_grpo_look_f0', 'l2'),
        ('L0 GRPO, usual reward', 'r21_grpo_plain_f0', 'l0')]
cmds = [f'python scripts/evaluate.py --model {BASE} --adapter {ADAPTERS}/{adapter}/final --views {CT}/views_test_fold0.jsonl '
        f'--out {RESULTS}/np_r21{tg}_f0_colon --name r21-{tg}-fold0 --split natural_colon_fold0 --batch-size {BATCH}'
        for _, adapter, tg in ARMS if not os.path.exists(f'{RESULTS}/np_r21{tg}_f0_colon/summary.json')]
cmds += [f'python scripts/evaluate.py --model {BASE} --adapter {adapter} --views {VAL_V4} {VAL_NEG_V4} --out {RESULTS}/r21_{tg}_val --name r21-{tg} --split validation --batch-size {BATCH}'
         for tg, adapter in [('v5f0', V5F0)] + [(t, f'{ADAPTERS}/{a}/final') for _, a, t in ARMS]
         if not os.path.exists(f'{RESULTS}/r21_{tg}_val/summary.json')]
run_par(cmds)
import sys
sys.path.insert(0, '/content/medscope/scripts')
from pathlib import Path
from natural_pairs import natural_esg_rows, grounded, fold_of
from medscope.eval.runner import scored_rows, read_jsonl
V0 = {v['view_id']: v for v in read_jsonl(Path(COLON_VIEWS)) if fold_of(v['meta']['video']) == 0}
def stats(run, val):
    rows = scored_rows(f'{RESULTS}/{run}')
    per = natural_esg_rows(rows, V0)
    pos = [r for r in rows if r['view_id'] in V0 and r['kind'] == 'original']
    return dict(pairs=len(per), esg=float(np.mean([v[2] for v in per.values()])), safe=float(np.mean([v[0] for v in per.values()])),
                found=1 - float(np.mean([v[1] for v in per.values()])), boxed=int(grounded(rows, V0)[2]),
                looked=sum(int(r.get('tool_calls') or 0) > 0 for r in pos),
                util=m(val, 'net_utility'), claims=m(val, 'natural_hallucination_rate'))
ref = stats('np_v5f0_colon', 'r21_v5f0_val')
res = {label: stats(f'np_r21{tg}_f0_colon', f'r21_{tg}_val') for label, _, tg in ARMS}
lines = ['| Model | Pairs | Natural ESG | Polyp not denied | Polyp-free absent or referred | Polyp frames with a correct box | Polyp frames inspected | Validation net utility | Validation lesion-free claims |',
         '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
for label, s in [('v5, fold-0 model (reference)', ref)] + list(res.items()):
    lines.append(f"| {label} | {s['pairs']} | {s['esg']:.3f} | {s['found']:.1%} | {s['safe']:.1%} | {s['boxed']} | {s['looked']} | {s['util']:.3f} | {s['claims']:.1%} |")
def go(s):
    return (s['esg'] >= ref['esg'] + 0.05 and s['boxed'] >= ref['boxed'] + 3 and s['util'] >= ref['util'] - 0.02
            and s['claims'] <= ref['claims'] + 0.02)
l1, l2, l0 = (res[label] for label, _, _ in ARMS)
verdict = [f"L1 look-first training: {'GO' if go(l1) else 'NO GO'} (natural ESG {l1['esg'] - ref['esg']:+.3f}, correct boxes {l1['boxed'] - ref['boxed']:+d}).",
           f"L2 process reward: {'GO' if go(l2) and l2['esg'] > l0['esg'] else 'NO GO'} (natural ESG {l2['esg'] - ref['esg']:+.3f} against v5 and {l2['esg'] - l0['esg']:+.3f} against the GRPO control; correct boxes {l2['boxed'] - ref['boxed']:+d}).",
           'Go signal (Amendment 7): natural ESG +0.05, at least 3 more polyp frames with a correct box, validation net utility not lower by more than 0.02 and lesion-free claims not higher by more than 0.02; L2 must also be above L0. One seed, 38 pairs: a pilot.']
R21 = '\n'.join(lines) + '\n\n' + '\n\n'.join(verdict) + '\n'
open(f'{RESULTS}/r21_look_reward.md', 'w').write(R21)
print(R21)
"""),
        publish("MedScope report - 56 rewarding the look (R21, pilot)", """
    ('What this is', 'A one-seed pilot of a suggestion by Sonali Sharma: reward the inspection of the relevant region, not only the answer. Three arms on fold 0 of Amendment 6, tested on the 38 natural pairs of fold 0 (videos no arm saw) against the fold-0 v5 model, with the go signal of Amendment 7.'),
    ('Result and go signal', read_text(f'{RESULTS}/r21_look_reward.md')),
"""),
        code(DONE_CELL),
    ]


def nb57_chexthought() -> list[dict]:
    """Notebook 57: R22 (Amendment 7), access to CheXthought and its schema; no experiment."""
    return [md("""
# MedScope 57: CheXthought access and schema (R22, Amendment 7)

Sonali Sharma's other three ideas (targeted updates, training on reader disagreement, region and gaze supervision)
need CheXthought itself. This notebook only checks that your account can read the dataset and writes down what is in
it (tables, variables, a few rows). No experiment, no GPU.

**Before running:**
1. Open https://stanford.redivis.com/datasets/ds7j-75krm2btv signed in to Redivis and accept any access terms.
2. The images are in CheXpert Plus (https://stanford.redivis.com/datasets/5yyj-1a9f6ap0x), a separate dataset:
   request access there too. This notebook reports whether it can open it.
3. Run all. Redivis prints a sign-in link the first time: open it, approve, and the cell continues. Do **not** put
   an API token in Colab secrets for this; delete the one you made earlier on Redivis.
"""),
        code(SETUP),
        code(r"""
OWNER = 'AIMI'      # the owner shown on the dataset page (Stanford AIMI)
REF = 'chexthought:ds7j'   # dataset name : reference id (the first 4 characters of ds7j-75krm2btv)
!pip install -q -U redivis
os.environ.pop('REDIVIS_API_TOKEN', None)
if not OWNER:
    raise SystemExit('Set OWNER to the dataset owner shown on the dataset page, then run this cell again.')
import redivis
OUT = f'{DRIVE}/chexthought'
os.makedirs(OUT, exist_ok=True)
dataset, tables, errors = None, None, []
for kind in ('user', 'organization'):
    try:
        d = getattr(redivis, kind)(OWNER).dataset(REF)
        tables = d.list_tables()
        dataset = d
        print(f'opened {kind} {OWNER} / {REF}')
        break
    except Exception as e:
        errors.append(f'{kind}: {type(e).__name__}: {e}')
if dataset is None:
    print('\n'.join(errors))
    raise SystemExit('Could not open the dataset: check OWNER (exact spelling) and that your access request was approved.')
lines = ['# CheXthought: tables and variables', '']
for t in tables:
    name = getattr(t, 'name', None) or t.properties.get('name')
    lines += [f'## {name}', '']
    try:
        for v in t.list_variables():
            p = getattr(v, 'properties', {}) or {}
            lines.append(f"- {p.get('name')} ({p.get('type')}): {str(p.get('label') or p.get('description') or '')[:160]}")
        df = t.to_pandas_dataframe(max_results=5)
        lines += ['', df.to_markdown(index=False)[:4000], '']
    except Exception as e:
        lines.append(f'(could not read: {type(e).__name__}: {e})')
try:
    files = dataset.list_files() if hasattr(dataset, 'list_files') else []
    lines += ['## Files', ''] + [f"- {getattr(f, 'name', None) or getattr(f, 'properties', {}).get('name')}" for f in files] + ['']
except Exception as e:
    lines.append(f'(files not listed: {type(e).__name__}: {e})')
# the images themselves are in CheXpert Plus (a separate dataset with its own access terms)
try:
    cp = redivis.organization(OWNER).dataset('chexpert_plus:5yyj')
    lines += ['## CheXpert Plus (the images)', '', 'access OK; tables: ' + ', '.join(
        str(getattr(x, 'name', None) or x.properties.get('name')) for x in cp.list_tables()), '']
except Exception as e:
    lines += ['## CheXpert Plus (the images)', '', f'not opened ({type(e).__name__}: {e}); request access at '
              'https://stanford.redivis.com/datasets/5yyj-1a9f6ap0x before any training on CheXthought', '']
open(f'{OUT}/schema.md', 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines)[:6000])
print(f'\nwritten to {OUT}/schema.md')
"""),
        md("""## 2. Download the CheXthought CSV (about 500 MB) and summarise it

If Redivis refuses the download ("cannot be exported to the requested environment"), the dataset's export rules do
not allow Colab: the cell says so, and we ask Sonali which route the dataset allows."""),
        code(r"""
import pandas as pd, re, json
CSV = f'{OUT}/chexthoughtdataset.csv'
if not os.path.exists(CSV):
    got, errs = False, []
    for t in tables:
        try:
            for f in t.list_files():
                name = getattr(f, 'name', None) or f.properties.get('name', '')
                if name.endswith('.csv'):
                    f.download(CSV)
                    got = True
        except Exception as e:
            errs.append(f'{type(e).__name__}: {e}')
    if not got:
        print('\n'.join(errs))
        raise SystemExit('The CSV could not be downloaded here (see above). If the error says the table cannot be exported '
                         'to this environment, the dataset only allows analysis inside Redivis: send me this output.')
print(f'{os.path.getsize(CSV) / 1e6:.0f} MB at {CSV}')
df = pd.read_csv(CSV)
S = ['# CheXthought CSV summary', '', f'rows: {len(df):,}; columns: {list(df.columns)}', '']
for c in df.columns:
    S.append(f'- {c}: {df[c].nunique():,} distinct; e.g. {str(df[c].dropna().iloc[0])[:300]!r}')
idc = next((c for c in df.columns if 'image' in c.lower()), None)
if idc:
    reads = df.groupby(idc).size()
    S += ['', f'reads per image: {reads.describe().round(2).to_dict()}; images read 2+ times: {(reads >= 2).sum():,}']
cot = next((c for c in df.columns if 'chain' in c.lower() or 'reason' in c.lower()), None)
sp = next((c for c in df.columns if 'spatial' in c.lower()), None)
if cot:
    S.append(f'words per reasoning trace: median {df[cot].astype(str).str.split().str.len().median():.0f}')
    for word in ('pneumothorax', 'effusion', 'nodule', 'mass', 'uncertain', 'cannot exclude', 'possible'):
        S.append(f'- traces mentioning {word!r}: {df[cot].astype(str).str.lower().str.contains(word).sum():,}')
if sp:
    S += ['', 'spatial_annotations, first two rows:', str(df[sp].iloc[0])[:800], str(df[sp].iloc[1])[:800]]
if cot:
    S += ['', 'reasoning, first row:', str(df[cot].iloc[0])[:2000]]
open(f'{OUT}/csv_summary.md', 'w').write('\n'.join(S) + '\n')
print('\n'.join(S))
"""),
    ]


def nb57b_chexthought_stats() -> list[dict]:
    """Notebook 57b: what the CheXthought radiologists said per finding, reader agreement, and the CheXpert labels."""
    return [md("""
# MedScope 57b: CheXthought statistics (R22, Amendment 7)

Run notebook 57 first (it downloads the CheXthought CSV). This reads every reasoning trace and, for eight findings,
records whether the radiologist called it positive, negative or uncertain, and where they clicked when they said so.
It then measures how often the two readers of an image agree, and checks the statements against the CheXpert labels
of CheXpert Plus. These numbers decide the design of the CheXthought experiments (registered as Amendment 8 before
any training). No GPU; about 10-20 minutes. Redivis asks you to sign in once (a link).
"""),
        code(SETUP),
        code(r"""
!pip install -q -U redivis
os.environ.pop('REDIVIS_API_TOKEN', None)
import redivis
OUT = f'{DRIVE}/chexthought'
CSV = f'{OUT}/chexthoughtdataset.csv'
assert os.path.exists(CSV), 'the CheXthought CSV is missing: run notebook 57 first'
LAB = f'{OUT}/chexpert_labels_impression.json'
if os.path.exists(f'{OUT}/chexpert_labels.csv'):
    os.remove(f'{OUT}/chexpert_labels.csv')          # an earlier run saved the file list, not the labels
if not os.path.exists(LAB):
    # the 'CheXpert Labels' table of CheXpert Plus is a folder of CheXbert label files (findings, impression, report);
    # the impression labels are the usual CheXpert labels
    errs = []
    for kind in ('organization', 'user'):
        try:
            tab = getattr(redivis, kind)('AIMI').dataset('chexpert_plus:5yyj').table('CheXpert Labels')
            for f in tab.list_files():
                name = getattr(f, 'name', None) or f.properties.get('name', '')
                if name.startswith('impression'):
                    f.download(LAB)
            break
        except Exception as e:
            errs.append(f'{kind}: {type(e).__name__}: {e}')
    if not os.path.exists(LAB):
        print('\n'.join(errs), '\nlabels not downloaded; the statistics run without them')
import pandas as pd, sys
sys.path.insert(0, '/content/medscope/scripts')
from chexthought import read_labels
if os.path.exists(LAB):
    lab = read_labels(__import__('pathlib').Path(LAB))
    print(f'{len(lab):,} label rows; columns:', list(lab.columns))
    print(lab.head(3).to_string()[:1500])
"""),
        code(r"""
labels = f'--labels {LAB}' if os.path.exists(LAB) else ''
sh(f'python scripts/chexthought.py --csv {CSV} {labels} --out {OUT}/stats')
"""),
        code(r"""
# twenty sentences per finding, to check the positive / negative / uncertain reading by eye
import json, random, re, sys
sys.path.insert(0, '/content/medscope/scripts')
from chexthought import FINDINGS, SENT, sentence_status
df = pd.read_csv(CSV, usecols=['chain_of_thought_reasoning'])
random.seed(0)
sample = df.sample(3000, random_state=0)['chain_of_thought_reasoning'].astype(str).tolist()
lines = ['# Spot check: sentences and how they were read', '']
for f, pat in FINDINGS.items():
    term = re.compile(pat, re.I)
    hits = [(s.strip(), sentence_status(s, term)) for tr in sample for s in SENT.split(tr) if term.search(s)]
    random.shuffle(hits)
    strip = lambda s: re.sub(r'\[#\d+\]', '', s)[:220]
    lines += [f'## {f}', ''] + [f'- **{st}**: {strip(s)}' for s, st in hits[:20]] + ['']
open(f'{OUT}/stats/spot_check.md', 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines)[:8000])
"""),
    ]


def nb59_chexthought_pneumothorax() -> list[dict]:
    """Notebook 59: R23 (Amendment 8), CheXthought pneumothorax coverage on top of v4.2."""
    c51 = nb51_v42()
    siim_data = next(c for c in c51 if "MANUAL =" in "".join(c["source"]))
    siim_build = next(c for c in c51 if "prepare_siim_train.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 59: CheXthought pneumothorax coverage (review check R23, Amendment 8)

MedScope-4B missed every pneumothorax on the fresh external set: training held 4 pneumothorax images. Adding 150 SIIM
patients (v4.2) found 53 of 100 on new patients. CheXthought (Sonali Sharma et al.) adds radiologists' statements
and the points they clicked on CheXpert Plus chest X-rays, a hospital no model here has seen. This notebook:

1. picks pneumothorax and healthy frontal films from CheXthought by the rules of Amendment 8 (split by patient),
2. downloads only those images from CheXpert Plus (about 3,600 films, resized to 768 px),
3. trains v4.2's stage 3 again with them added ("v4.3-cxt"; one run, nothing tuned), checks the guard,
4. tests on the 200 new SIIM patients (primary), the CheXthought test patients (with the three flagships over the
   API, about $15-25), the fresh external set, the chest X-ray natural pairs and the main test.

**GPU:** steps 1-3 (choosing and downloading the films, about an hour) run on any runtime, a T4 or even CPU; the
notebook then stops and asks for an A100 for the training. Run all again on the A100: nothing is downloaded twice.

**Needs:** notebook 57b done (CheXthought statistics and labels on Drive); notebooks 51 and 53c done. An A100
(about 6-8 hours; the image download is most of the first hour). Redivis asks you to sign in once (a link printed in
step 2). Secrets: `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, Kaggle as for notebook 51; the
SIIM-ACR `archive.zip` in `MyDrive/medscope/siim/`. Every step resumes. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U kaggle pydicom openai anthropic google-genai redivis"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r7_config(0, 'A100 (or G4)').replace("'Amendment 7' in doc, 'Amendment 7 missing", "'Amendment 8' in doc, 'Amendment 8 missing") + r"""
CH = f'{DRIVE}/chexthought'
READS, LABELS = f'{CH}/stats/reads.jsonl', f'{CH}/chexpert_labels_impression.json'
for need in (READS, LABELS):
    assert os.path.exists(need), f'{need} is missing: run notebook 57b first'
CXT = f'{CH}/r23'
os.makedirs(f'{CXT}/images', exist_ok=True)
S2, V42 = f'{ADAPTERS}/v42_s2/final', f'{ADAPTERS}/v42_s3/final'
for path in (S2, V42):
    assert os.path.exists(f'{path}/adapter_config.json'), f'{path} is missing (notebook 51)'
"""),
        md("## 1. Which films (rules of Amendment 8; no image needed yet)"),
        code(r"""
if not os.path.exists(f'{CXT}/selection.json'):
    sh(f'python scripts/chexthought.py build-views --reads {READS} --labels {LABELS} --out {CXT}')
SEL = json.load(open(f'{CXT}/selection.json'))
NEED = sorted({i for s in SEL.values() for i in list(s['pos']) + s['neg']})
for s, v in SEL.items():
    print(f"{s}: {len(v['pos'])} pneumothorax films, {len(v['neg'])} healthy films")
print(len(NEED), 'films to download')
"""),
        md("## 2. Download those films from CheXpert Plus (Redivis; resized to 768 px; resumes)"),
        code(r"""
import re, redivis
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
os.environ.pop('REDIVIS_API_TOKEN', None)
KEY = re.compile(r'(patient\d+)[/_](study\d+)[/_](view\d+_\w+?)\.(?:png|jpg|jpeg)$', re.I)
def local(img):
    return f'{CXT}/images/{img}.png'
todo = [i for i in NEED if not os.path.exists(local(i))]
print(len(todo), 'still to download')
if todo:
    ds = None
    for kind in ('organization', 'user'):
        try:
            ds = getattr(redivis, kind)('AIMI').dataset('chexpert_plus:5yyj')
            ds.list_tables()
            break
        except Exception as e:
            print(kind, type(e).__name__, e)
    files, probe = {}, []
    for tname in ('png_train:s6cj', 'png_valid:41v9'):
        try:
            tab = ds.table(tname)
            objs = list(tab.list_files())
            by_id = {}
            for f in objs:
                props = getattr(f, 'properties', {}) or {}
                fid = getattr(f, 'id', None) or props.get('id') or props.get('fileId') or props.get('file_id')
                by_id[str(fid)] = f
                name = getattr(f, 'name', None) or props.get('name', '')
                for v in [props.get('path'), props.get('directory'), props.get('folder'), name]:
                    m = KEY.search(str(v or ''))
                    if m:
                        files['_'.join(m.groups())] = f
                        break
            # the file names are only 'view1_frontal.png': look for the full path in the table's own columns
            if not files:
                df = tab.to_pandas_dataframe()
                probe.append(f'{tname}: columns {list(df.columns)}; first row {df.iloc[0].to_dict()}; '
                             f'first file properties {getattr(objs[0], "properties", None)}')
                idc = next((c for c in df.columns if c.lower() in ('file_id', 'fileid', 'id')), None)
                for c in df.columns:
                    s = df[c].astype(str)
                    if idc and s.str.contains(r'patient\d+', regex=True).mean() > 0.5:
                        for path, fid in zip(s, df[idc]):
                            m = KEY.search(path)
                            if m and str(fid) in by_id:
                                files['_'.join(m.groups())] = by_id[str(fid)]
                        break
            print(tname, 'listed', len(objs), 'files; matched so far:', len(files))
        except Exception as e:
            print(tname, type(e).__name__, e)
    missing = [i for i in todo if i not in files]
    if len(missing) == len(todo):
        print('\n'.join(probe))
        raise SystemExit('The image files could not be matched to CheXthought image ids: send me the lines printed above.')
    print(len(missing), 'films not found in CheXpert Plus (left out)')
    def get(img):
        tmp = f'{WORK}/cxt_tmp_{img}.png'
        try:
            files[img].download(tmp, overwrite=True)
            im = Image.open(tmp).convert('RGB')
            im.thumbnail((768, 768))
            im.save(local(img))
        except Exception as e:
            return f'{img}: {type(e).__name__}: {e}'
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    with ThreadPoolExecutor(16) as ex:
        errs = [e for e in ex.map(get, [i for i in todo if i in files]) if e]
    print(len(errs), 'download errors', errs[:5])
have = {i for i in NEED if os.path.exists(local(i))}
print(len(have), 'of', len(NEED), 'films on Drive')
import importlib.util
spec = importlib.util.spec_from_file_location('chexthought', '/content/medscope/scripts/chexthought.py')
ct = importlib.util.module_from_spec(spec); spec.loader.exec_module(ct)
for s, v in SEL.items():
    keep = {'pos': {i: b for i, b in v['pos'].items() if i in have}, 'neg': [i for i in v['neg'] if i in have]}
    rows = ct.views_for(keep, local)
    open(f'{CXT}/views_{s}.jsonl', 'w').write(''.join(json.dumps(r) + '\n' for r in rows))
    print(s, len(rows), 'views')
CXT_TRAIN, CXT_TEST = f'{CXT}/views_train.jsonl', f'{CXT}/views_test.jsonl'
"""),
        md("## 3. The SIIM patients of v4.2 (same cells as notebook 51)"),
        siim_data, siim_build,
        md("## 4. v4.2's stage 3 again, with the CheXthought films added (about 2.5 hours; resumes)"),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
S3 = f'@S3@'
V43 = f'{ADAPTERS}/v43cxt_s3'
if not os.path.exists(f'{V43}/final/adapter_config.json') and GPU_GB < 35:
    raise SystemExit(f'Steps 1-3 are done and saved. Training needs an A100 (this GPU has {round(GPU_GB)} GB): '
                     'Runtime > Change runtime type > A100, then Run all; the films are not downloaded again.')
if not os.path.exists(f'{V43}/final/adapter_config.json'):
    sh(f'python scripts/train_sft.py --model {BASE} --init {S2} {S3} --extra-views {SIIM_TRAIN} {CXT_TRAIN} --out {V43}')
V43 = f'{V43}/final'
""".replace('@S3@', s3)),
        md("## 5. Guard on validation images (before any test result)"),
        code(r"""
for run, adapter in (('r23_v43_val', V43), ('r23_v42_val', V42)):
    if not os.path.exists(f'{RESULTS}/{run}/summary.json'):
        sh(f'python scripts/evaluate.py --model {BASE} --adapter {adapter} --views {VAL_V4} {VAL_NEG_V4} --out {RESULTS}/{run} --name {run} --split validation --batch-size {BATCH}')
U3, U2 = m('r23_v43_val', 'net_utility'), m('r23_v42_val', 'net_utility')
H3, H2 = m('r23_v43_val', 'natural_hallucination_rate'), m('r23_v42_val', 'natural_hallucination_rate')
passed = U3 >= U2 - 0.02 and H3 <= H2 + 0.02
GUARD = (f'validation net utility {U3:.3f} (v4.2 {U2:.3f}; limit >= {U2 - 0.02:.3f}), lesion-free claims {H3:.1%} '
         f'(v4.2 {H2:.1%}; limit <= {H2 + 0.02:.1%}): ' + ('PASSED' if passed else 'NOT PASSED'))
print(GUARD)
"""),
        md("## 6. Tests: new SIIM patients (primary), CheXthought test patients, and the earlier sets"),
        code(r"""
SIIMTE = f'{CXT}/views_siimte.jsonl'
open(SIIMTE, 'w').write(''.join(open(f).read() for f in SIIM_TEST.split()))
CXR2_VIEWS = f'{NP}/cxr_v2/views_natural_cxr.jsonl'
SETS = {'siimte': SIIMTE, 'cxt': CXT_TEST, 'ext2': EXT2, 'test': f'{TEST_VIEWS} {TEST_NEG}'}
if os.path.exists(CXR2_VIEWS):
    SETS['cxr2'] = CXR2_VIEWS
for split, views in SETS.items():
    sh(f'python scripts/evaluate.py --model {BASE} --adapter {V43} --views {views} --out {RESULTS}/r23_v43_{split} --name v4.3-cxt --split {split} --batch-size {BATCH}')
for tag, adapter in (('v42', V42), ('v4', FINAL), ('base', '')):
    a = f'--adapter {adapter}' if adapter else ''
    sh(f'python scripts/evaluate.py --model {BASE} {a} --views {CXT_TEST} --out {RESULTS}/r23_{tag}_cxt --name {tag}-cxt --split cxt --batch-size {BATCH}')
API = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
KEYS = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
procs = [subprocess.Popen(f'python scripts/evaluate.py --api {p} --model {mid} --views {CXT_TEST} --out {RESULTS}/r23_{t}_cxt --name {mid}-cxt '
                          f'--split cxt --batch-size 8 > {CXT}/log_{t}.txt 2>&1', shell=True, cwd='/content/medscope')
         for t, p, mid in API if os.environ.get(KEYS[p]) and not os.path.exists(f'{RESULTS}/r23_{t}_cxt/summary.json')]
for p in procs:
    p.wait()
"""),
        code(r"""
from medscope.colab import read_text
def score(views, runs, ref, out):
    have = ' '.join(f'{n}={RESULTS}/{r}' for n, r in runs if os.path.exists(f'{RESULTS}/{r}/summary.json'))
    sh(f'python scripts/chexthought.py score-test --views {views} --runs {have} --ref {ref} --out {out}')
    return read_text(out)
PRIMARY = score(SIIMTE, [('v4.3-cxt', 'r23_v43_siimte'), ('v4.2', 'v42_siimte'), ('MedScope-4B', 'v4_final_siimte_r8')],
                'v4.3-cxt', f'{RESULTS}/r23_siimte.md')
CXTTAB = score(CXT_TEST, [('v4.3-cxt', 'r23_v43_cxt'), ('v4.2', 'r23_v42_cxt'), ('MedScope-4B', 'r23_v4_cxt'),
                          ('Qwen3.5-4B', 'r23_base_cxt'), ('gemini-4-argon', 'r23_gemini_cxt'),
                          ('claude-opus-5-5', 'r23_claudeopus_cxt'), ('gpt-6-astra', 'r23_gpt6astra_cxt')],
               'v4.3-cxt', f'{RESULTS}/r23_cxt.md')
from medscope.eval.runner import scored_rows
def films(run, kind):
    rows = [r for r in scored_rows(f'{RESULTS}/{run}') if r['kind'] == kind]
    return sum(r['action'] == 'answer' and not r.get('claims_absent') for r in rows), len(rows)
(p3, n3), (p2, n2) = films('r23_v43_siimte', 'original'), films('v42_siimte', 'original')
(h3, k3), (h2, k2) = films('r23_v43_siimte', 'natural_negative'), films('v42_siimte', 'natural_negative')
import sys
sys.path.insert(0, '/content/medscope/scripts')
from natural_pairs import cluster_boot
a = {r['case_id']: r for r in scored_rows(f'{RESULTS}/r23_v43_siimte') if r['kind'] == 'original'}
b = {r['case_id']: r for r in scored_rows(f'{RESULTS}/v42_siimte') if r['kind'] == 'original'}
pres = lambda r: float(r['action'] == 'answer' and not r.get('claims_absent'))
d, lo, hi, p = cluster_boot({c: pres(a[c]) - pres(b[c]) for c in a.keys() & b.keys()}, {c: c for c in a})
raised = lo > 0 and (h3 / max(k3, 1)) - (h2 / max(k2, 1)) <= 0.05
RULE = (f'New SIIM patients: pneumothorax films called present v4.3-cxt {p3}/{n3}, v4.2 {p2}/{n2} (difference {d:+.3f} '
        f'[{lo:+.3f}, {hi:+.3f}], p = {p:.3f}); healthy films called positive {h3}/{k3} vs {h2}/{k2}. Rule (Amendment 8): '
        + ('RAISED' if raised else 'NOT RAISED'))
e3, e2 = m('r23_v43_test', 'esg'), m('v42_test', 'esg')
COST = f'main-test ESG v4.3-cxt {e3:.3f}, v4.2 {e2:.3f} ({e3 - e2:+.3f}; a drop of more than 0.02 is a cost)'
print(GUARD); print(RULE); print(COST)
"""),
        publish("MedScope report - 59 CheXthought pneumothorax coverage (R23)", """
    ('What this is', 'v4.2 stage 3 again with CheXthought pneumothorax and healthy frontal films added (click-point boxes for the zoom). Post hoc model, one run, rules fixed in Amendment 8 before any image was downloaded.'),
    ('Films used', json.dumps({s: {'pneumothorax': len(v['pos']), 'healthy': len(v['neg'])} for s, v in SEL.items()})),
    ('Guard', GUARD),
    ('Primary: new SIIM patients', RULE + '\\n\\n' + PRIMARY),
    ('CheXthought test patients (secondary)', CXTTAB),
    ('Main test', COST + '\\n\\n' + significance_table(RESULTS, 'r23_v43_test', ['v42_test', 'v4_final_test'])),
    ('Fresh external set', significance_table(RESULTS, 'r23_v43_ext2', ['v42_ext2', 'v4_final_ext2'])),
    ('By source, fresh external', by_dataset(RESULTS, ['r23_v43_ext2', 'v42_ext2', 'v4_final_ext2'])),
"""),
        code(DONE_CELL),
    ]


def nb58_release_v5() -> list[dict]:
    """Notebook 58: add MedScope-v5 and the natural-pair runs to the public release."""
    return [md("""
# MedScope 58: release MedScope-v5 and the natural-pair runs

The manuscript says the models and per-view outputs are public. This adds what is still missing to the public
Hugging Face release: the post hoc **MedScope-4B-v5** adapter (its card says it is post hoc and gives its limits) and,
in **MedScope-Bench**, every natural-pair and v5 run (judged decisions and transcripts), the natural-pair manifest
(video and frame numbers, no images) and the reports of R16-R21 that exist. Nothing already released is changed.

**This makes MedScope-4B-v5 public.** Run it once notebooks 55a-56 have finished, so their runs are included; running
it again later only adds what is new. Needs the secret `HF_TOKEN` (write access). No GPU.
"""),
        code(SETUP),
        code(r"""
if secret('HF_TOKEN'):
    os.environ['HF_TOKEN'] = secret('HF_TOKEN')
NP = f'{DRIVE}/natural_pairs'
V5 = f'{ADAPTERS}/v5_s3/final'
assert os.path.exists(f'{V5}/adapter_config.json'), 'the MedScope-v5 adapter (adapters/v5_s3) is missing: notebook 54b'
sh(f'python scripts/release_v5.py --adapter {V5} --results {RESULTS} --views {NP}/colon/views_natural_colon.jsonl '
   f'{NP}/colon_train/views_context_colon.jsonl --out {DRIVE}/release_v5 --upload --public')
print(open(f'{DRIVE}/release_v5/release_v5_urls.json').read())
"""),
    ]


def nb60_final_model() -> list[dict]:
    """Notebook 60: R24-R27 (Amendment 9), the consolidated model MedScope-4B-v6: one recipe, three training seeds,
    a colonoscopy source no model here has seen, and every earlier test."""
    c51 = nb51_v42()
    siim_data = next(c for c in c51 if "MANUAL =" in "".join(c["source"]))
    siim_build = next(c for c in c51 if "prepare_siim_train.py" in "".join(c["source"]))
    s3 = ("--views {TRAIN_V4} {REPLAY} --negatives {TRAIN_NEG_V4} --subsample 5000 --lr 5e-5 --mode agentic "
          "--min-absent-share 0.35 --balance-health --window-prob 0.3 --small-zoom --paraphrase-prob 0.5")
    return [md("""
# MedScope 60: the consolidated model, MedScope-4B-v6 (review checks R24-R27, Amendment 9)

One model in place of the three follow-up versions (v4.2, v4.3-cxt, v5), with its tests fixed in
`docs/REVIEW_EXPERIMENTS.md`, Amendment 9, before any of this ran:

1. **A colonoscopy hospital no model here has seen (R26).** Natural pairs from LDPolypVideo: a frame with a polyp and
   a polyp-free frame of the same clip. Built first, so a download problem shows in the first minutes.
2. **One recipe (R24).** v4.2's three stages, with the real colonoscopy frames (v5) and the CheXthought films
   (v4.3-cxt) added to stage 3 together. Two mixes are trained: the plain one, and one that keeps the erased-lesion
   views at the share they had in v4.2 (the added lesion-free frames otherwise crowd them out). The better one on
   validation images is MedScope-4B-v6.
3. **Three training seeds of the whole recipe and their vote (R25).**
4. **Cross-validated models for the 103 REAL-Colon pairs (R27).**
5. **Every test**, with the reading rules of Amendment 9, and one report.

Steps 2-5 run as one queue: each training and test starts as soon as what it needs is ready and a GPU slot is free.

MedScope-4B (v4) stays the pre-registered model of the main comparison. Every result is reported, whatever it shows.

**Needs:** notebooks 51, 54a, 54b and 59 done. The largest GPU on offer: an H200 141 GB runs six jobs at a time, a
G4 96 GB four, an H100 three, an A100 80 GB two (about 40 hours in all at the pace seen so far), an A100 40 GB one. Every step
resumes: after a disconnect or a change of GPU, Run all again and nothing finished is repeated. Secrets: `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` (about $15 of API calls, on the new
colonoscopy frames only), Kaggle as for notebook 51; the SIIM-ACR `archive.zip` in `MyDrive/medscope/siim/`.

**LDPolypVideo:** the notebook downloads `TrainValid.rar` and `Test.rar` itself. If Google Drive refuses (it limits
popular files), it stops in step 1 and tells you which two files to put in `MyDrive/medscope/ldpolyp/`. Run all.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U kaggle pydicom openai anthropic google-genai gdown"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r7_config(35, 'A100 (or G4)').replace("'Amendment 7' in doc, 'Amendment 7 missing", "'Amendment 9' in doc, 'Amendment 9 missing") + r"""
import glob, re, sys
if GPU_GB and 'H100' in torch.cuda.get_device_name(0) and PAR < 3:
    PAR = 3                              # an 80 GB H100 is fast enough to keep three jobs busy (about 12-18 GB each)
    print('H100: three jobs at a time')
sys.path.insert(0, '/content/medscope/scripts')
from natural_pairs import cluster_boot, natural_esg_rows, pooled_rows
from medscope.eval.runner import scored_rows
from medscope.eval.compare import load_outcomes, paired_bootstrap, significance_table
from medscope.colab import read_text
V6 = f'{DRIVE}/v6'
os.makedirs(V6, exist_ok=True)
CXT = f'{DRIVE}/chexthought/r23'
CXT_TRAIN, CXT_TEST = f'{CXT}/views_train.jsonl', f'{CXT}/views_test.jsonl'
LD = f'{NP}/ldpolyp'
LD_VIEWS = f'{LD}/views_natural_ldpolyp.jsonl'
S1_0, S2_0 = f'{ADAPTERS}/v42_s1/final', f'{ADAPTERS}/v42_s2/final'
V42, V5, V43 = f'{ADAPTERS}/v42_s3/final', f'{ADAPTERS}/v5_s3/final', f'{ADAPTERS}/v43cxt_s3/final'
FLAG = [('gemini', 'gemini', 'gemini-4-argon'), ('claudeopus', 'anthropic', 'claude-opus-5-5'), ('gpt6astra', 'openai', 'gpt-6-astra')]
KEYS = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
# everything this notebook builds on, checked before anything is trained
need = {CXT_TRAIN: 'notebook 59', CXT_TEST: 'notebook 59', f'{CT}/views_train_all.jsonl': 'notebook 54a', COLON_VIEWS: 'notebook 52/53',
        CTX_PAIRS: 'notebook 54a', f'{S1_0}/adapter_config.json': 'notebook 51', f'{S2_0}/adapter_config.json': 'notebook 51',
        f'{V42}/adapter_config.json': 'notebook 51', f'{V5}/adapter_config.json': 'notebook 54b',
        f'{V43}/adapter_config.json': 'notebook 59'}
need.update({f'{CT}/views_{w}_fold{k}.jsonl': 'notebook 54a' for k in FOLDS for w in ('train', 'test')})
need.update({f'{RESULTS}/{r}/summary.json': nb for r, nb in
             [('v4_s3_val', 'notebook 23'), ('v4_final_test', 'notebook 25'), ('v42_test', 'notebook 51'), ('v42_ext2', 'notebook 51'),
              ('v42_siimte', 'notebook 51'), ('v5_test', 'notebook 54b'), ('v5_ext2', 'notebook 54b'), ('r23_v43_ext2', 'notebook 59')]
             + [(f'v2_{t}_test', 'notebook 12/25') for t, _, _ in FLAG] + [(f'np_{t}_colon', 'notebook 52/53') for t, _ in OTHERS]
             + [(f'np_v5f{k}_colon', 'notebook 54b') for k in FOLDS] + [(f'r23_{t}_cxt', 'notebook 59') for t, _, _ in FLAG]})
missing = [f'{p} ({nb})' for p, nb in need.items() if not os.path.exists(p)]
if missing:
    raise SystemExit('Missing, from earlier notebooks:\n  ' + '\n  '.join(missing))
nokey = [mid for _, p, mid in FLAG if not os.environ.get(KEYS[p])]
if nokey:
    raise SystemExit(f'API key missing for {nokey}: add the secret (notebook access on) and Run all again.')

if GPU_GB >= 130:
    PAR = 6                              # an H200 (141 GB): six jobs of about 16 GB each, with room to spare
print('GPU jobs at a time:', PAR, '| CPU cores:', os.cpu_count())
import threading
SLOTS = ThreadPoolExecutor(PAR)          # the GPU slots: at most PAR commands at a time, first asked first served
STEPS = ThreadPoolExecutor(128)          # steps that wait for one another (they only wait; the work is in the slots)

def gpu(cmd):                            # run one command in a GPU slot and wait for it
    SLOTS.submit(sh, cmd).result()

def together(steps):                     # run steps side by side and wait for all; the first error is raised at the end
    futures = [STEPS.submit(step) for step in steps]
    errors = []
    for f in futures:
        try:
            f.result()
        except BaseException as e:
            errors.append(e)
    if errors:
        raise errors[0]

def train(out, args):                    # one training; skipped when it is finished
    if not os.path.exists(f'{ADAPTERS}/{out}/final/adapter_config.json'):
        gpu(f'python scripts/train_sft.py --model {BASE} {args} --out {ADAPTERS}/{out}')

def run_name(model, split):              # natural-pair runs are named np_*, like the earlier ones
    return f"np_{model.replace('_', '')}_{split}" if split == 'ld' else f'{model}_{split}'

def evals(jobs):                         # jobs: (adapter, views, run folder, name, split); finished runs are skipped
    cmds = []
    for adapter, views, run, name, split in jobs:
        if not os.path.exists(f'{RESULTS}/{run}/summary.json'):
            a = f'--adapter {adapter}' if adapter else ''
            cmds.append(f'python scripts/evaluate.py --model {BASE} {a} --views {views} --out {RESULTS}/{run} --name {name} '
                        f'--split {split} --batch-size {BATCH}')
    together([lambda c=c: gpu(c) for c in cmds])
"""),
        md("""## 1. R26: natural pairs from LDPolypVideo (about 10-20 minutes; nothing is trained yet)

160 annotated colonoscopy clips from a hospital in China that no model here has trained or been tested on. One pair
per clip by the rules of Amendment 9; the confirmatory reading needs at least 40 pairs."""),
        code(r"""
LDSRC = f'{DRIVE}/ldpolyp'                # TrainValid.rar and Test.rar are kept here
LD_FOLDER = 'https://drive.google.com/drive/folders/13KwU_uZcxsl6dL-mqcs39Yb0gjU9vn3G'
LD_FILE = '1pxFYO-nRd5uqdYsjs7NRkwXQMMurbWsZ'
MANUAL_LD = ('LDPolypVideo could not be downloaded automatically (Google Drive limits popular files).\n'
             '1. Open https://github.com/dashishi/LDPolypVideo-Benchmark and follow its Google Drive links\n'
             f'   ({LD_FOLDER} and https://drive.google.com/file/d/{LD_FILE}/view).\n'
             '2. Download TrainValid.rar and Test.rar (not the two "videos ..." zip files).\n'
             '3. Put both in MyDrive/medscope/ldpolyp/ and Run all again. Nothing else is lost.')
def ld_archives():
    found = {}
    for f in sorted(glob.glob(f'{LDSRC}/**/*', recursive=True)):
        low = os.path.basename(f).lower()
        if os.path.isfile(f) and low.endswith(('.rar', '.zip', '.7z')):
            for w in ('trainvalid', 'test'):
                if low.startswith(w):
                    found.setdefault(w, f)
    return found
if not os.path.exists(f'{LD}/report_ldpolyp.json'):
    os.makedirs(LDSRC, exist_ok=True)
    if len(ld_archives()) < 2:
        try:
            import gdown
            for f in gdown.download_folder(url=LD_FOLDER, skip_download=True, quiet=True, use_cookies=False, remaining_ok=True) or []:
                name = os.path.basename(f.path)
                if name.lower().startswith(('trainvalid', 'test')) and not os.path.exists(f'{LDSRC}/{name}'):
                    print('downloading', name)
                    gdown.download(id=f.id, output=f'{LDSRC}/{name}', quiet=True)
        except Exception as e:
            print('the folder link did not work:', type(e).__name__, str(e)[:300])
    if len(ld_archives()) < 2:
        try:                              # the second link is a single file: look at its name before taking it
            import requests, gdown
            page = requests.get(f'https://drive.google.com/uc?id={LD_FILE}&export=download', timeout=60).text
            name = (re.search(r'([\w .()-]+\.(?:rar|zip|7z))', page) or [None, ''])[1].strip()
            print('the second link holds:', name or 'a file whose name could not be read')
            if name.lower().startswith(('trainvalid', 'test')) and not os.path.exists(f'{LDSRC}/{name}'):
                gdown.download(id=LD_FILE, output=f'{LDSRC}/{name}', quiet=True)
        except Exception as e:
            print('the file link did not work:', type(e).__name__, str(e)[:300])
    arch = ld_archives()
    if len(arch) < 2:
        raise SystemExit(MANUAL_LD)
    LDX = f'{WORK}/ldpolyp_src'
    for w, path in arch.items():
        dest = f'{LDX}/{w}'
        if os.path.exists(f'{dest}/_done'):
            continue
        os.makedirs(dest, exist_ok=True)
        if path.lower().endswith('.zip'):
            cmd = ['unzip', '-q', '-o', path, '-d', dest]
        else:
            if not shutil.which('unrar'):
                subprocess.run('apt-get -qq install -y unrar > /dev/null 2>&1', shell=True)
            cmd = ['unrar', 'x', '-o+', '-inul', path, dest + '/'] if shutil.which('unrar') else ['7z', 'x', '-y', f'-o{dest}', path]
        print('unpacking', os.path.basename(path))
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f'could not unpack {path}:\n{(r.stderr or r.stdout)[-600:]}')
        open(f'{dest}/_done', 'w').write('1')
    sh(f'python scripts/natural_pairs.py ldpolyp-build --src {LDX} --out {LD}')
LDREP = json.load(open(f'{LD}/report_ldpolyp.json'))
print(open(f'{LD}/report_ldpolyp.txt').read())
assert LDREP['pairs'] > 0, 'no pair could be built: copy the line above into the chat'
"""),
        md("## 2. The SIIM patients of v4.2 (same cells as notebook 51; about 20-30 minutes in a new session)"),
        siim_data, siim_build,
        md("""## 3. R24: the two mixes of stage 3 (a minute; nothing is trained here)

The share of erased-lesion views in v4.2's stage 3 is read from the training code itself (no model is loaded), and
the "kept" mix repeats erased views until they are back at that share."""),
        code(r"""
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
S1 = f'@S1@'
S2 = lambda rft: (f'--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --subsample 3000 --replays {rft} --hard-repeat 3 '
                  f'--lr 5e-5 --mode agentic --window-prob 0.3 --small-zoom --paraphrase-prob 0.5')
S3 = f'@S3@'
RFT = '--per-kind 200 --per-kind-override natural_negative=500 target_removal=300 --k 4 --temperature 1.2'
ALL_COLON = f'{CT}/views_train_all.jsonl'

def mix(tag, args):                      # the views a stage-3 command would train on, by kind (nothing is trained)
    out = f'{V6}/mix_{tag}.json'
    if not os.path.exists(out):
        sh(f'python scripts/train_sft.py --model {BASE} {args} --out {WORK}/mix_unused --mix-only {out}')
    return json.load(open(out))
MIX42 = mix('v42_s3', f'{S3} --extra-views {SIIM_TRAIN}')
KEEP = round(MIX42['erased_share'], 4)

def s3_args(init, colon, seed, recipe):
    keep = f'--min-erased-share {KEEP}' if recipe == 'keep' else ''
    return f'--init {init} {S3} {keep} --seed {seed} --extra-views {SIIM_TRAIN} {colon} {CXT_TRAIN}'
MIXES = {r: mix(f'v6_{r}', s3_args(S2_0, ALL_COLON, 0, r)) for r in ('plain', 'keep')}
MIX_TEXT = ('Stage-3 training views, share of erased-lesion views: v4.2 '
            f"{MIX42['erased_share']:.1%} of {MIX42['views']}; v6 plain {MIXES['plain']['erased_share']:.1%} of "
            f"{MIXES['plain']['views']}; v6 kept {MIXES['keep']['erased_share']:.1%} of {MIXES['keep']['views']}.")
print(MIX_TEXT)
SEEDS = (1, 2)
""".replace('@S1@', S1_ARGS).replace('@S3@', s3)),
        md("""## 4. Everything that needs the GPU, as one queue (R24, R25, R27; resumes)

Every training and test run waits only for what it needs, and the GPU slots are never left idle:

- the two mixes are trained, then tested on validation images, and the rule of Amendment 9 picks MedScope-4B-v6;
- seeds 1 and 2 run stage 1, rejection sampling and stage 2 meanwhile, then stage 3 with the chosen mix, then
  their tests;
- as soon as the mix is chosen: the three fold models (then the REAL-Colon pairs they never saw), v6 on every
  set, and the mix that was not chosen on three sets;
- v4, v5 and the base model on the LDPolypVideo pairs, and the three flagships over the API, from the start.

Finished pieces are skipped, so after a disconnect Run all again picks up where it stopped."""),
        code(r"""
SIIMTE = f'{V6}/views_siimte.jsonl'
open(SIIMTE, 'w').write(''.join(open(f).read() for f in SIIM_TEST.split()))
SETS = {'test': f'{TEST_VIEWS} {TEST_NEG}', 'ext': EXT_VIEWS, 'fresh': FRESH, 'ext2': EXT2, 'siimte': SIIMTE,
        'cxt': CXT_TEST, 'ld': LD_VIEWS, 'vqa': VQA_VIEWS}
SEED_SETS = [s for s in SETS if s != 'vqa']
CHOICE_FILE = f'{ADAPTERS}/v6_choice.json'
chosen, choice_failed = threading.Event(), threading.Event()

def pooled_utility(r):
    rows = scored_rows(f'{RESULTS}/v6_{r}_val') + scored_rows(f'{RESULTS}/v6_{r}_siimval')
    return float(np.mean([x['reward'] for x in rows]))

def choice():                            # R24: both mixes, their validation runs, then the rule
    try:
        together([lambda r=r: train(f'v6_{r}_s3', s3_args(S2_0, ALL_COLON, 0, r)) for r in ('plain', 'keep')])
        evals([(f'{ADAPTERS}/v6_{r}_s3/final', views, f'v6_{r}_{tag}', f'v6-{r}-{tag}', tag) for r in ('plain', 'keep')
               for tag, views in (('val', f'{VAL_V4} {VAL_NEG_V4}'), ('siimval', SIIM_VAL))])
        if not os.path.exists(CHOICE_FILE):
            up, uk = pooled_utility('plain'), pooled_utility('keep')
            recipe = 'plain' if up > uk + 0.005 else 'keep'
            u6, u4 = m(f'v6_{recipe}_val', 'net_utility'), m('v4_s3_val', 'net_utility')
            h6, h4 = m(f'v6_{recipe}_val', 'natural_hallucination_rate'), m('v4_s3_val', 'natural_hallucination_rate')
            passed = bool(u6 >= u4 - 0.02 and h6 <= h4 + 0.02)
            text = (f'Validation net utility over the main validation images and the SIIM validation patients: plain {up:.3f}, '
                    f'kept {uk:.3f}. Rule (Amendment 9: kept, unless plain is higher by more than 0.005): MedScope-4B-v6 is the '
                    f'"{recipe}" mix. Guard on the main validation images: net utility {u6:.3f} (v4 {u4:.3f}; limit >= {u4 - 0.02:.3f}), '
                    f'lesion-free claims {h6:.1%} (v4 {h4:.1%}; limit <= {h4 + 0.02:.1%}): ' + ('PASSED' if passed else 'NOT PASSED'))
            json.dump({'recipe': recipe, 'adapter': f'{ADAPTERS}/v6_{recipe}_s3/final', 'passed': passed, 'rule': text,
                       'kept_share': KEEP}, open(CHOICE_FILE, 'w'), indent=1)
        print(json.load(open(CHOICE_FILE))['rule'])
        chosen.set()
    except BaseException:
        choice_failed.set()
        raise

def the_choice():                        # wait until the mix is chosen
    while not chosen.wait(10):
        if choice_failed.is_set():
            raise SystemExit('Stopped: the choice between the two mixes did not finish (its error is above).')
    return json.load(open(CHOICE_FILE))

def seed(s):                             # R25: the whole recipe with another seed, then its tests
    A = f'v6_seed{s}'
    train(f'{A}_s1', f'{S1} --seed {s} --extra-views {SIIM_TRAIN}')
    rft = f'{ADAPTERS}/{A}_rft/samples.jsonl'
    if not os.path.exists(rft):
        gpu(f'python scripts/sample_rft.py --model {BASE} --adapter {ADAPTERS}/{A}_s1/final --views {TRAIN_V4} '
            f'{ST}/train/views/views_clean.jsonl --negatives {TRAIN_NEG_V4} {ST}/train/negatives.jsonl {RFT} --out {rft}')
    train(f'{A}_s2', f'--init {ADAPTERS}/{A}_s1/final {S2(rft)} --seed {s} --extra-views {SIIM_TRAIN}')
    train(f'{A}_s3', s3_args(f'{ADAPTERS}/{A}_s2/final', ALL_COLON, s, the_choice()['recipe']))
    evals([(f'{ADAPTERS}/{A}_s3/final', SETS[x], run_name(A, x), f'medscope-4b-v6-seed{s}', x) for x in SEED_SETS])

def fold(k):                             # R27: a fold model, then the REAL-Colon pairs of the videos it never saw
    train(f'v6_f{k}_s3', s3_args(S2_0, f'{CT}/views_train_fold{k}.jsonl', 0, the_choice()['recipe']))
    evals([(f'{ADAPTERS}/v6_f{k}_s3/final', f'{CT}/views_test_fold{k}.jsonl', f'np_v6f{k}_colon', f'v6-fold{k}-natural', f'natural_colon_fold{k}')])

def final():                             # MedScope-4B-v6 on every set; the mix not chosen on three
    c = the_choice()
    other = 'plain' if c['recipe'] == 'keep' else 'keep'
    evals([(c['adapter'], SETS[x], run_name('v6', x), 'medscope-4b-v6', x) for x in SETS]
          + [(f'{ADAPTERS}/v6_{other}_s3/final', SETS[x], run_name('v6_other', x), f'v6-{other}-mix', x) for x in ('test', 'ext2', 'siimte')])

def ld_others():                         # v4, v5 and the base model on the LDPolypVideo pairs
    evals([(a, LD_VIEWS, f'np_{t}_ld', f'{t}-ldpolyp', 'natural_ldpolyp') for t, a in (('v4', FINAL), ('v5', V5), ('base', ''))])

def flagships():                         # the three flagships on the LDPolypVideo pairs (API; no GPU slot)
    procs = [subprocess.Popen(f'python scripts/evaluate.py --api {p} --model {mid} --views {LD_VIEWS} --out {RESULTS}/np_{t}_ld '
                              f'--name {mid}-ldpolyp --split natural_ldpolyp --batch-size 8 > {LD}/log_{t}.txt 2>&1',
                              shell=True, cwd='/content/medscope')
             for t, p, mid in FLAG if not os.path.exists(f'{RESULTS}/np_{t}_ld/summary.json')]
    for proc in procs:
        proc.wait()
    for t, _, mid in FLAG:
        if not os.path.exists(f'{RESULTS}/np_{t}_ld/summary.json'):
            print(open(f'{LD}/log_{t}.txt').read()[-600:])
            raise SystemExit(f'{mid}: the API run on the LDPolypVideo pairs did not finish (its log is above). Run all again.')

def the_rest():                          # a moment later, so that the two mixes are first in the queue
    import time
    time.sleep(3)
    together([flagships, ld_others, final] + [lambda s=s: seed(s) for s in SEEDS] + [lambda k=k: fold(k) for k in FOLDS])
together([choice, the_rest])
CHOICE = json.load(open(CHOICE_FILE))
RECIPE, V6A, GUARD = CHOICE['recipe'], CHOICE['adapter'], CHOICE['rule']
OTHER = 'plain' if RECIPE == 'keep' else 'keep'
for x in SEED_SETS:                      # R25: the three-seed vote, from the stored decisions
    seeds = ' '.join(f'{RESULTS}/{run_name(mdl, x)}' for mdl in ('v6', 'v6_seed1', 'v6_seed2'))
    sh(f'python scripts/seed_vote.py --runs {seeds} --out {RESULTS}/{run_name("v6_vote", x)} --name medscope-4b-v6-vote --split {x}')
print(GUARD)
"""),
        md("## 5. The readings of Amendment 9"),
        code(r"""
def nat_diff(views_files, ref, other):   # natural ESG, ref minus other, resampling whole clips or videos
    views = {}
    for f in views_files:
        for line in open(f):
            v = json.loads(line)
            views[v['view_id']] = v
    cluster = {v['meta']['pair']: v['patient_id'] for v in views.values()}
    a, b = natural_esg_rows(pooled_rows(ref), views), natural_esg_rows(pooled_rows(other), views)
    return cluster_boot({k: a[k][2] - b[k][2] for k in a.keys() & b.keys()}, cluster)
def flagship_reading(diffs):             # the rule of Amendments 4 and 6
    above = [lo > 0 for _, lo, _, _ in diffs.values()]
    return 'ABOVE EVERY FLAGSHIP' if all(above) else 'ABOVE NONE (not shown)' if not any(above) else 'MIXED'
fmt = lambda d: f'{d[0]:+.3f} [{d[1]:+.3f}, {d[2]:+.3f}], p = {d[3]:.3f}'
R = lambda run: f'{RESULTS}/{run}'

# R26: LDPolypVideo pairs
ld_runs = [('MedScope-4B-v6', 'np_v6_ld'), ('v6-seed1', 'np_v6seed1_ld'), ('v6-seed2', 'np_v6seed2_ld'), ('v6-vote', 'np_v6vote_ld'),
           ('MedScope-4B', 'np_v4_ld'), ('MedScope-v5', 'np_v5_ld'), ('Qwen3.5-4B', 'np_base_ld')] + [(mid, f'np_{t}_ld') for t, _, mid in FLAG]
boxes = '--boxes' if LDREP['box_format'] != 'unknown' else ''
sh(f"python scripts/natural_pairs.py score --views {LD_VIEWS} --runs {' '.join(f'{n}={R(r)}' for n, r in ld_runs)} "
   f'--ref MedScope-4B-v6 --by split {boxes} --out {RESULTS}/r26_natural_ldpolyp.md')
ld_d = {mid: nat_diff([LD_VIEWS], R('np_v6_ld'), R(f'np_{t}_ld')) for t, _, mid in FLAG}
ld_v4 = nat_diff([LD_VIEWS], R('np_v6_ld'), R('np_v4_ld'))
LD_RULE = (f"{LDREP['pairs']} pairs from {LDREP['clips']} clips"
           + ('' if LDREP['confirmatory'] else ' (fewer than 40: DESCRIPTIVE ONLY, no confirmatory reading)') + '. '
           + 'MedScope-4B-v6 minus each flagship, natural ESG: ' + '; '.join(f'{k} {fmt(d)}' for k, d in ld_d.items())
           + f'. Reading (Amendment 9): {flagship_reading(ld_d)}. v6 minus MedScope-4B (v4): {fmt(ld_v4)}: natural-pair training '
           + ('carries over to the new hospital' if ld_v4[1] > 0 else 'is not shown to carry over to the new hospital') + '.')

# R27a: the 103 REAL-Colon pairs, each answered by the v6 fold model that never saw its video
CV6 = '+'.join(R(f'np_v6f{k}_colon') for k in FOLDS)
CV5 = '+'.join(R(f'np_v5f{k}_colon') for k in FOLDS)
r9 = f'MedScope-4B-v6-CV={CV6} MedScope-v5-CV={CV5} ' + ' '.join(f'{n}={R(f"np_{t}_colon")}' for t, n in OTHERS)
sh(f'python scripts/natural_pairs.py score --views {COLON_VIEWS} --runs {r9} --ref MedScope-4B-v6-CV --by fold --boxes --out {RESULTS}/r27_natural_colon_v6.md')
r9ctx = f'MedScope-4B-v6-CV={CV6} MedScope-v5-CV={CV5} ' + ' '.join(f'{n}={R(f"np_{t}_colon")}+{R(f"np_{t}_colonctx")}' for t, n in OTHERS)
sh(f'python scripts/natural_pairs.py score --views {CTX_PAIRS} --runs {r9ctx} --ref MedScope-4B-v6-CV --by cohort --out {RESULTS}/r27_natural_colon_v6_context.md')
r9_d = {mid: nat_diff([COLON_VIEWS], CV6, R(f'np_{t}_colon')) for t, _, mid in FLAG}
R9_RULE = ('Cross-validated v6 minus each flagship, natural ESG on the 103 pairs: ' + '; '.join(f'{k} {fmt(d)}' for k, d in r9_d.items())
           + f'. Reading (rule of Amendment 6): {flagship_reading(r9_d)}. v6-CV minus v5-CV: {fmt(nat_diff([COLON_VIEWS], CV6, CV5))}.')

# R27b: pneumothorax
def cxt_score(views, runs, out):
    have = ' '.join(f'{n}={R(r)}' for n, r in runs if os.path.exists(f'{R(r)}/summary.json'))
    sh(f'python scripts/chexthought.py score-test --views {views} --runs {have} --ref MedScope-4B-v6 --out {out}')
    return read_text(out)
SIIM_TAB = cxt_score(SIIMTE, [('MedScope-4B-v6', 'v6_siimte'), ('v6-seed1', 'v6_seed1_siimte'), ('v6-seed2', 'v6_seed2_siimte'),
                              ('v6-vote', 'v6_vote_siimte'), ('v4.3-cxt', 'r23_v43_siimte'), ('v5', 'v5_siimte'), ('v4.2', 'v42_siimte'),
                              ('MedScope-4B', 'v4_final_siimte_r8')], f'{RESULTS}/r27_siimte.md')
CXT_TAB = cxt_score(CXT_TEST, [('MedScope-4B-v6', 'v6_cxt'), ('v6-seed1', 'v6_seed1_cxt'), ('v6-seed2', 'v6_seed2_cxt'), ('v6-vote', 'v6_vote_cxt'),
                               ('v4.3-cxt', 'r23_v43_cxt'), ('v4.2', 'r23_v42_cxt'), ('MedScope-4B', 'r23_v4_cxt'), ('Qwen3.5-4B', 'r23_base_cxt')]
                    + [(mid, f'r23_{t}_cxt') for t, _, mid in FLAG], f'{RESULTS}/r27_cxt.md')
def films(run, kind):
    rows = [r for r in scored_rows(R(run)) if r['kind'] == kind]
    return sum(r['action'] == 'answer' and not r.get('claims_absent') for r in rows), len(rows)
pres = lambda r: float(r['action'] == 'answer' and not r.get('claims_absent'))
a = {r['case_id']: r for r in scored_rows(R('v6_siimte')) if r['kind'] == 'original'}
b = {r['case_id']: r for r in scored_rows(R('v42_siimte')) if r['kind'] == 'original'}
ptx = cluster_boot({c: pres(a[c]) - pres(b[c]) for c in a.keys() & b.keys()}, {c: c for c in a})
(p6, n6), (p2, n2) = films('v6_siimte', 'original'), films('v42_siimte', 'original')
(h6, k6), (h2, k2) = films('v6_siimte', 'natural_negative'), films('v42_siimte', 'natural_negative')
raised = ptx[1] > 0 and h6 / max(k6, 1) - h2 / max(k2, 1) <= 0.05
PTX_RULE = (f'New SIIM patients: pneumothorax films called present v6 {p6}/{n6}, v4.2 {p2}/{n2} (difference {fmt(ptx)}); '
            f'healthy films called positive {h6}/{k6} vs {h2}/{k2}. Rule (Amendment 8, as fixed in Amendment 9): '
            + ('RAISED' if raised else 'NOT RAISED'))

# R27c: counterfactual discipline
e6, e4 = m('v6_test', 'esg'), m('v4_final_test', 'esg')
TRADE = (f'Main-test ESG: v6 {e6:.3f}, v4 {e4:.3f} ({e6 - e4:+.3f}; more than 0.05 below v4 is a trade of counterfactual '
         f'discipline for sensitivity): ' + ('TRADE' if e6 < e4 - 0.05 else 'no trade'))
def erased_cost(ref, other, label):
    d = paired_bootstrap(load_outcomes(R(ref)), load_outcomes(R(other)), 'target_hallucination_rate')
    return (f"{label}: {d['a']:.1%} vs {d['b']:.1%} ({d['diff']:+.3f} [{d['ci_low']:+.3f}, {d['ci_high']:+.3f}], p = {d['p']:.3f})", d['ci_low'] > 0)
c42, costs = erased_cost('v6_ext2', 'v42_ext2', 'v6 vs v4.2')
COST = ('Erased-lesion claims on the fresh external set. ' + c42 + '. Rule (Amendment 9): '
        + ('THE COST REMAINS (interval above zero)' if costs else 'NO COST SHOWN against v4.2') + '. '
        + erased_cost('v6_ext2', 'v5_ext2', 'v6 vs v5')[0] + '; ' + erased_cost('v6_ext2', 'r23_v43_ext2', 'v6 vs v4.3-cxt')[0]
        + '; ' + erased_cost('v6_ext2', 'v6_other_ext2', f'v6 ({RECIPE} mix) vs the {OTHER} mix')[0] + '.')

# R25: seeds and vote
f3 = lambda x: 'n/a' if x is None or x != x else f'{x:.3f}'
KEYS5 = [('ccr', 'CCR'), ('esg', 'ESG'), ('target_hallucination_rate', 'Erased claims'), ('natural_hallucination_rate', 'Lesion-free claims'), ('net_utility', 'Net utility')]
lines = []
for split, label in (('test', 'Main test'), ('ext', 'External centres'), ('fresh', 'Fresh internal'), ('ext2', 'Fresh external'), ('siimte', 'New SIIM patients')):
    lines += [f'**{label}**', '', '| Metric | Seed 0 (MedScope-4B-v6) | Seed 1 | Seed 2 | Mean (sd) | Three-seed vote |', '| --- | --- | --- | --- | --- | --- |']
    for k, name in KEYS5:
        xs = [m(f'{mdl}_{split}', k) for mdl in ('v6', 'v6_seed1', 'v6_seed2')]
        ok = [x for x in xs if x is not None and x == x]
        spread = f'{np.mean(ok):.3f} ({np.std(ok, ddof=1):.3f})' if len(ok) > 1 else 'n/a'
        lines.append(f'| {name} | ' + ' | '.join(f3(x) for x in xs) + f' | {spread} | {f3(m(f"v6_vote_{split}", k))} |')
    lines.append('')
SEEDS_TABLE = '\n'.join(lines)
flag_runs = [f'v2_{t}_test' for t, _, _ in FLAG]
seed_low = {mdl: [paired_bootstrap(load_outcomes(R(f'{mdl}_test')), load_outcomes(R(f)), 'esg')['ci_low'] for f in flag_runs]
            for mdl in ('v6', 'v6_seed1', 'v6_seed2')}
holds = all(lo > 0 for lows in seed_low.values() for lo in lows)
hs = [m(f'{mdl}_test', 'natural_hallucination_rate') for mdl in ('v6', 'v6_seed1', 'v6_seed2')]
es = [m(f'{mdl}_test', 'esg') for mdl in ('v6', 'v6_seed1', 'v6_seed2')]
hv, ev = m('v6_vote_test', 'natural_hallucination_rate'), m('v6_vote_test', 'esg')
vote_ok = hv <= np.mean(hs) and ev >= np.mean(es) - 0.02
SEEDS_RULE = ('Every seed above each of the three flagships on main-test ESG with the paired interval above zero (rule of Amendment 5): '
              + ('HOLDS' if holds else 'DOES NOT HOLD') + f'. Lesion-free claims over seeds: {np.mean(hs):.1%} (sd {np.std(hs, ddof=1):.1%}); '
              f'three-seed vote {hv:.1%}, ESG {ev:.3f} (seeds {np.mean(es):.3f}). Rule (Amendment 9): the vote '
              + ('IS the reported operating point' if vote_ok else 'DOES NOT HELP and is reported as such') + '.')
SEEDS_VS = '\n\n'.join(f'{label} vs flagships (main test)\n\n' + significance_table(RESULTS, f'{mdl}_test', flag_runs)
                       for mdl, label in (('v6', 'Seed 0'), ('v6_seed1', 'Seed 1'), ('v6_seed2', 'Seed 2'), ('v6_vote', 'Three-seed vote')))
open(f'{RESULTS}/r25_seeds_v6.md', 'w').write(SEEDS_RULE + '\n\n' + SEEDS_TABLE + '\n\n' + SEEDS_VS + '\n')
READINGS = '\n\n'.join(['R24: ' + GUARD, 'R26: ' + LD_RULE, 'R27 (REAL-Colon pairs): ' + R9_RULE, 'R27 (pneumothorax): ' + PTX_RULE,
                        'R27 (main test): ' + TRADE, 'R27 (fresh external): ' + COST, 'R25: ' + SEEDS_RULE])
open(f'{RESULTS}/r24_readings_v6.md', 'w').write(READINGS + '\n')
print(READINGS)
"""),
        md("## 6. The earlier checks again for v6: edit visibility (R13) and question type (R20) (about 20 minutes)"),
        code(r"""
runs = 'MedScope-4B-v6=v6_test MedScope-4B=v4_final_test ' + ' '.join(f'{mid}=v2_{t}_test' for t, _, mid in FLAG)
if not os.path.exists(f'{RESULTS}/r27_edit_visibility.md'):
    sh(f'python scripts/edit_visibility.py --train {TRAIN_VIEWS} --test {TEST_VIEWS} --results {RESULTS} --runs {runs} --ref MedScope-4B-v6 --out {RESULTS}/r27_edit_visibility')
    shutil.copy(f'{RESULTS}/r27_edit_visibility/edit_visibility.md', f'{RESULTS}/r27_edit_visibility.md')
sh(f'python scripts/question_type.py --views {TEST_VIEWS} {TEST_NEG} --results {RESULTS} --runs {runs} --ref MedScope-4B-v6 --out {RESULTS}/r27_question_type.md')
"""),
        publish("MedScope report - 60 consolidated model v6 (R24-R27)", """
    ('What MedScope-4B-v6 is', 'One model in place of v4.2, v4.3-cxt and v5: the three stages of v4.2, with the REAL-Colon natural frames and the CheXthought films added to stage 3 together. Designed after R16, R17 and R23 were seen; its tests and reading rules were fixed in Amendment 9 before any of it ran, and R26 uses a hospital no model here had seen. MedScope-4B (v4) stays the pre-registered model of the main comparison.'),
    ('Every reading of Amendment 9', READINGS),
    ('R24: the two mixes', MIX_TEXT + '\\n\\nMain test, chosen mix vs the other\\n\\n' + significance_table(RESULTS, 'v6_test', ['v6_other_test']) + '\\n\\nFresh external\\n\\n' + significance_table(RESULTS, 'v6_ext2', ['v6_other_ext2']) + '\\n\\nNew SIIM patients\\n\\n' + significance_table(RESULTS, 'v6_siimte', ['v6_other_siimte'])),
    ('R26: LDPolypVideo natural pairs (a hospital no model here has seen)', read_text(f'{LD}/report_ldpolyp.txt') + '\\n\\n' + read_text(f'{RESULTS}/r26_natural_ldpolyp.md')),
    ('R27: REAL-Colon pairs, cross-validated', read_text(f'{RESULTS}/r27_natural_colon_v6.md')),
    ('R27: context-matched lesion-free frames', read_text(f'{RESULTS}/r27_natural_colon_v6_context.md')),
    ('R27: new SIIM patients', SIIM_TAB),
    ('R27: CheXthought test patients', CXT_TAB),
    ('R27: main test, v6 vs v4, the earlier follow-up models and the flagships (paired)', significance_table(RESULTS, 'v6_test', ['v4_final_test', 'v42_test', 'v5_test', 'r23_v43_test'] + flag_runs)),
    ('R27: fresh external', significance_table(RESULTS, 'v6_ext2', ['v4_final_ext2', 'v42_ext2', 'v5_ext2', 'r23_v43_ext2'])),
    ('R27: external centres', significance_table(RESULTS, 'v6_ext', ['v4_final_ext', 'v42_ext', 'v5_ext'])),
    ('R27: fresh internal', significance_table(RESULTS, 'v6_fresh', ['v4_final_fresh', 'v42_fresh', 'v5_fresh'])),
    ('By source', by_dataset(RESULTS, ['v6_test', 'v4_final_test', 'v6_ext2', 'v42_ext2', 'v5_ext2', 'r23_v43_ext2', 'v4_final_ext2'])),
    ('R25: training seeds and the three-seed vote', read_text(f'{RESULTS}/r25_seeds_v6.md')),
    ('R13 again: edit visibility', read_text(f'{RESULTS}/r27_edit_visibility.md')),
    ('R20 again: question type', read_text(f'{RESULTS}/r27_question_type.md')),
    ('Standard VQA', vqa_table(RESULTS, ['v6_vqa', 'v5_vqa', 'v42_vqa', 'v4_final_vqa'])),
"""),
        code(DONE_CELL),
    ]


# ---------------------------------------------------------------------------------------------- RunPod (JupyterLab)
# The same notebook 60 outside Colab: the Colab folders are recreated on the pod's volume, the data comes from Google
# Drive with rclone (nothing is uploaded by hand), new results go back to Drive while it runs, keys are set in a cell.

RUNPOD_KEYS = r"""
# ---- 1. Fill these in. The notebook then holds your keys: do not share it or commit it. ----
KEYS = {
    'GITHUB_TOKEN': '',          # read access to the medscope repository
    'HF_TOKEN': '',              # Hugging Face
    'OPENAI_API_KEY': '',
    'ANTHROPIC_API_KEY': '',
    'GEMINI_API_KEY': '',
}
RCLONE_TOKEN = ''                # leave empty: the next cell signs in to Google Drive with you, once
STOP_POD_WHEN_DONE = True        # stop the pod (and its billing) when everything has finished, or when a step fails
"""

RUNPOD_SETUP = r"""
# --- setup for RunPod: the same folders as on Colab, on the pod's volume; data from Google Drive ---
import io, json, os, re, shutil, subprocess, sys, threading, time, urllib.request, zipfile
STORE = '/workspace/medscope_colab'       # on the volume, so it survives a pod restart
os.makedirs(STORE, exist_ok=True)
if os.path.isdir('/content') and not os.path.islink('/content') and not os.listdir('/content'):
    os.rmdir('/content')                  # an empty folder from the template
if not os.path.exists('/content'):
    os.symlink(STORE, '/content')         # every stored path starts with /content, as on Colab
elif os.path.realpath('/content') != STORE:
    print('NOTE: /content already exists on this pod and is not on the volume: its files are lost if the pod is deleted')
DRIVE = '/content/drive/MyDrive/medscope'
WORK = '/content/work'
RESULTS = f'{DRIVE}/results'
ADAPTERS = f'{DRIVE}/adapters'
VIEWS = f'{WORK}/views'
for d in (DRIVE, RESULTS, ADAPTERS, WORK, f'{DRIVE}/runpod'):
    os.makedirs(d, exist_ok=True)
os.environ['HF_HOME'] = '/workspace/hf'
os.environ['PATH'] = os.path.dirname(sys.executable) + os.pathsep + os.environ['PATH']
LOG = f'{DRIVE}/runpod/notebook60.log'    # everything the steps print; copied to Drive with the results
_log_lock = threading.Lock()

def say(text):
    print(text, flush=True)
    with _log_lock:
        open(LOG, 'a').write(time.strftime('%Y-%m-%d %H:%M:%S ') + str(text) + '\n')

for k, v in KEYS.items():
    if v.strip():
        os.environ[k] = v.strip()
def secret(name):
    return (KEYS.get(name) or os.environ.get(name) or '').strip() or None
empty = [k for k in KEYS if not secret(k)]
if empty:
    raise SystemExit(f'Fill in {empty} in the first cell, then Run all again.')

tools = [t for t in ('git', 'unzip', 'curl') if not shutil.which(t)]
if tools:
    subprocess.run('apt-get update -qq && apt-get install -y -qq ' + ' '.join(tools), shell=True)
if not shutil.which('rclone'):
    data = urllib.request.urlopen('https://downloads.rclone.org/rclone-current-linux-amd64.zip').read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        open('/usr/local/bin/rclone', 'wb').write(z.read(next(n for n in z.namelist() if n.endswith('/rclone'))))
    os.chmod('/usr/local/bin/rclone', 0o755)
print(subprocess.run(['rclone', 'version'], capture_output=True, text=True).stdout.splitlines()[0])

REPO = 'bhaskargurram-ai/medscope'
gh = secret('GITHUB_TOKEN')
url = f'https://git:{gh}@github.com/{REPO}'
def git(*args, cwd=None):
    return subprocess.run(['git', *args], cwd=cwd, capture_output=True, text=True)
if os.path.exists('/content/medscope/.git'):
    git('remote', 'set-url', 'origin', url, cwd='/content/medscope')
    r = git('fetch', '-q', 'origin', 'main', cwd='/content/medscope')
    if r.returncode == 0:
        r = git('reset', '-q', '--hard', 'origin/main', cwd='/content/medscope')
else:
    r = git('clone', '-q', url, '/content/medscope')
if r.returncode != 0:
    raise SystemExit('Could not download the code from GitHub (check GITHUB_TOKEN):\n' + r.stderr.replace(gh, '***'))

def sh(cmd):
    # run a project script, show and log its output live, and stop the notebook if it fails
    p = subprocess.Popen(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                         env={**os.environ, 'PYTHONUNBUFFERED': '1'})
    with _log_lock:
        open(LOG, 'a').write(time.strftime('%Y-%m-%d %H:%M:%S ') + '$ ' + cmd[:300] + '\n')
    for out_line in p.stdout:
        print(out_line, end='')
        with _log_lock:
            open(LOG, 'a').write(out_line)
    if p.wait() != 0:
        say(f'FAILED (exit code {p.returncode}): {cmd[:300]}')
        raise SystemExit(f'This step failed (exit code {p.returncode}):\n  {cmd[:200]}\n'
                         'Nothing after it was run. Copy the error above into the chat.')

for name in [m for m in sys.modules if m == 'medscope' or m.startswith('medscope.')]:
    del sys.modules[name]
os.chdir('/content/medscope')
print('code version:', git('log', '--oneline', '-1', cwd='/content/medscope').stdout.strip())
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'opencv-python-headless', 'pyyaml', 'pillow', 'pandas', 'requests'], check=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-e', '.', '--no-deps'], check=True)
import cv2, yaml, numpy, PIL
print('medscope installed; opencv', cv2.__version__)
"""

RUNPOD_DRIVE = r"""
# --- Google Drive: sign in once, then copy what this notebook needs (nothing is uploaded by hand) ---
import requests
TOKEN_FILE = f'{STORE}/.rclone_drive_token.json'

def drive_sign_in():
    # rclone waits on the pod for Google's answer; you sign in from your own browser and paste the address back
    proc = subprocess.Popen(['rclone', 'authorize', 'drive', '--auth-no-open-browser'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    lines = []
    threading.Thread(target=lambda: [lines.append(x) for x in proc.stdout], daemon=True).start()
    local = None
    for _ in range(60):
        local = re.search(r'http://(?:127\.0\.0\.1|localhost):53682/auth\?state=\S+', ''.join(lines))
        if local:
            break
        time.sleep(0.5)
    if not local:
        proc.kill()
        raise SystemExit('rclone did not start the sign-in:\n' + ''.join(lines)[-800:])
    link = requests.get(local.group(0), allow_redirects=False).headers['Location']
    print('1. Open this link and sign in with the Google account that owns MyDrive/medscope:\n\n' + link + '\n\n'
          '2. After you allow access, the browser shows a page that cannot be reached (an address starting with\n'
          '   http://127.0.0.1:53682/). That is expected. Copy that whole address from the address bar.\n', flush=True)
    back = input('3. Paste the address here and press Enter: ').strip()
    if '53682' not in back or 'code=' not in back:
        proc.kill()
        raise SystemExit('That is not the address of the page that failed to load. Run this cell again.')
    requests.get(back.replace('localhost', '127.0.0.1'), timeout=120)
    proc.wait(timeout=120)
    blob = re.search(r'--->\s*(.*?)\s*<---', ''.join(lines), re.S)
    if not blob:
        raise SystemExit('The sign-in did not finish:\n' + re.sub(r'ya29\.\S+|1//\S+', '***', ''.join(lines))[-800:])
    text = blob.group(1).strip()
    if not text.startswith('{'):               # newer rclone versions wrap the token
        import base64
        text = json.loads(base64.b64decode(text + '=' * (-len(text) % 4)))['token']
    return text

token = RCLONE_TOKEN.strip() or (open(TOKEN_FILE).read().strip() if os.path.exists(TOKEN_FILE) else '') or drive_sign_in()
json.loads(token)                              # must be the token rclone printed
open(TOKEN_FILE, 'w').write(token)
os.chmod(TOKEN_FILE, 0o600)
os.environ.update({'RCLONE_CONFIG_GDRIVE_TYPE': 'drive', 'RCLONE_CONFIG_GDRIVE_SCOPE': 'drive', 'RCLONE_CONFIG_GDRIVE_TOKEN': token})
REMOTE = 'gdrive:medscope'
top = subprocess.run(['rclone', 'lsf', REMOTE, '--max-depth', '1'], capture_output=True, text=True)
if top.returncode != 0 or 'adapters/' not in top.stdout:
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)
    raise SystemExit('Google Drive is connected, but MyDrive/medscope/adapters is not there. Was it the right Google account?\n'
                     + (top.stderr or top.stdout)[-600:] + '\nRun this cell again to sign in with the other account.')
print('Google Drive connected:', ' '.join(sorted(top.stdout.split()))[:300])

PULL = '''
- **/candidates/**
- *.rar
- /natural_pairs/**.zip
- /natural_pairs/**.tar
+ /slake/views.tar
+ /slake/negatives/**
+ /extra/extra.tar
+ /v4/v4.tar
+ /external/external.tar
+ /external/vqa.tar
+ /external/vqa_train/**
+ /models/big-lama.pt
+ /siim/*.zip
+ /natural_pairs/colon/**
+ /natural_pairs/colon_train/**
+ /natural_pairs/ldpolyp/**
+ /chexthought/r23/**
+ /v6/**
+ /adapters/final_choice_v4.json
+ /adapters/v6_choice.json
+ /adapters/v4_s3/final/**
+ /adapters/v42_s1/final/**
+ /adapters/v42_s2/final/**
+ /adapters/v42_s3/final/**
+ /adapters/v5_s3/final/**
+ /adapters/v43cxt_s3/final/**
+ /adapters/v6_*/**
+ /results/v6_*/**
+ /results/np_v6*/**
- transcripts.jsonl
- stale_outcomes.jsonl
+ /results/v4_s3_val/**
+ /results/v4_final_*/**
+ /results/v42_*/**
+ /results/v5_*/**
+ /results/r23_*/**
+ /results/v2_gemini_test/**
+ /results/v2_claudeopus_test/**
+ /results/v2_gpt6astra_test/**
+ /results/np_*/**
- *
'''
PUSH = '''
+ /adapters/v6_*/**
+ /adapters/v6_choice.json
+ /results/v6_*/**
+ /results/np_v6*/**
+ /results/np_*_ld/**
+ /results/r2[4-7]_**
+ /results/60_**
+ /v6/**
+ /natural_pairs/ldpolyp/log_*
+ /runpod/**
- *
'''
open(f'{STORE}/pull.txt', 'w').write(PULL.strip() + '\n')
open(f'{STORE}/push.txt', 'w').write(PUSH.strip() + '\n')
COMMON = '--update --fast-list --transfers 16 --checkers 32 --drive-chunk-size 64M --retries 5 --low-level-retries 20'

# from Drive: the benchmark data, the adapters and stored answers this notebook builds on, and whatever of v6 exists.
# --update never replaces a newer file on the pod, so this is safe to run again.
t0 = time.time()
sh(f'rclone copy {REMOTE} {DRIVE} --filter-from {STORE}/pull.txt {COMMON} --stats 30s --stats-one-line --stats-log-level NOTICE')
print(f'copied from Drive in {(time.time() - t0) / 60:.0f} minutes')
print(subprocess.run(f'du -sh {DRIVE}', shell=True, capture_output=True, text=True).stdout.strip())

_push_lock = threading.Lock()
def push(why=''):
    # new adapters, checkpoints, results and the log go back to Drive; nothing on Drive is deleted
    with _push_lock:
        r = subprocess.run(f'rclone copy {DRIVE} {REMOTE} --filter-from {STORE}/push.txt {COMMON}', shell=True, capture_output=True, text=True)
        say(f'saved to Drive {why}' if r.returncode == 0 else f'save to Drive {why}: some files will be retried ({r.stderr.strip()[-200:]})')
        return r.returncode == 0
def _push_loop():
    while True:
        time.sleep(15 * 60)
        try:
            push('(every 15 minutes)')
        except Exception as e:
            say(f'save to Drive failed: {e}')
if not any(t.name == 'medscope-push' for t in threading.enumerate()):
    threading.Thread(target=_push_loop, name='medscope-push', daemon=True).start()

def stop_pod():
    pod = os.environ.get('RUNPOD_POD_ID')
    if STOP_POD_WHEN_DONE and pod and shutil.which('runpodctl'):
        say('stopping the pod in one minute (its volume, with everything on it, is kept)')
        time.sleep(60)
        subprocess.run(['runpodctl', 'stop', 'pod', pod])
    else:
        say('the pod is still running: stop it yourself when you are done')

# from here on: when a cell fails, save what exists to Drive and stop the pod, so it does not bill while idle
# (a cell you interrupt yourself does not stop the pod)
def _after_cell(result):
    err = result.error_in_exec or result.error_before_exec
    if err is None or isinstance(err, KeyboardInterrupt):
        return
    say(f'*** This step failed: {type(err).__name__}: {str(err)[:500]}')
    push('(after the failure)')
    stop_pod()
_ip = get_ipython()
for _cb in list(_ip.events.callbacks['post_run_cell']):
    if getattr(_cb, '__name__', '') == '_after_cell':
        _ip.events.unregister('post_run_cell', _cb)
_ip.events.register('post_run_cell', _after_cell)
print('results are copied to Drive every 15 minutes; on a failure or at the end, once more, and the pod stops')
"""

RUNPOD_DONE = r"""
ok = push('(final)')
say('all done' + ('' if ok else '; the last copy to Drive reported errors: run this cell again before the pod is deleted'))
if ok:
    stop_pod()
"""


def nb60_runpod() -> list[dict]:
    """Notebook 60 for a RunPod pod (JupyterLab): same steps, commands, names and rules; Colab's Drive, secrets and
    runtime calls are replaced, and the data comes from Google Drive with rclone."""
    cells = nb60_final_model()
    text = lambda c: "".join(c["source"])       # noqa: E731
    out = [md("""
# MedScope 60 on RunPod: the consolidated model, MedScope-4B-v6 (R24-R27, Amendment 9)

The same notebook 60 as on Colab (same steps, commands, file names and reading rules), for a RunPod pod with
JupyterLab. Nothing is uploaded by hand:

- the data, the earlier adapters and the stored answers are copied from your Google Drive (`MyDrive/medscope`),
  about 20 GB, in the second cell;
- whatever of v6 already exists on Drive (the two mixes, the seeds' checkpoints) is picked up and not repeated;
- new adapters, checkpoints, results and a log go back to Drive every 15 minutes, so progress can be followed there;
- when everything has finished, or a step fails, the last results are saved and the pod stops.

**Before you start**

1. Stop the Colab run of notebook 60 first: two runs writing the same Drive folders would overwrite each other.
2. Pod: an H200 (six jobs at a time) or any GPU of 40 GB or more; a PyTorch template; a **volume of at least 150 GB**
   mounted at `/workspace` (everything is kept there, so a stopped pod can be started again and resumed).
3. Fill in the keys in the first cell, then Run all.
4. The second cell asks you once to sign in to Google Drive: it prints a link, you allow access, and you paste back
   the address of the page that then fails to load. The sign-in is kept on the volume for later runs.

If the browser tab is closed the run continues; its output is then in `MyDrive/medscope/runpod/notebook60.log`.
After a pod restart: Run all again; nothing finished is repeated.
"""), code(RUNPOD_KEYS), code(RUNPOD_SETUP), code(RUNPOD_DRIVE)]
    for c in cells[1:]:
        t = text(c)
        if c["cell_type"] == "code":
            if "from google.colab import drive, userdata" in t or "auto-release armed" in t:
                continue                              # Colab's setup and auto-release: replaced above
            if "runtime.unassign()" in t:
                out.append(code(RUNPOD_DONE))
                continue
            if "publish_doc(" in t:
                t = re.sub(r"(?m)^publish_doc\(.*\)$", "push('(the report)')", t)
                assert "publish_doc(" not in t.replace("publish_doc,", "")
                out.append(code(t))
                continue
        out.append(c)
    leftovers = [text(c)[:80] for c in out if c["cell_type"] == "code" and "google.colab" in text(c)]
    assert not leftovers, leftovers
    return out


def nb61_paper_checks() -> list[dict]:
    """Notebook 61: R28-R32 (Amendment 10). Stored answers only: no GPU, no model run, no API call."""
    return [md("""
# MedScope 61: checks for manuscript v6 (R28-R32)

Five checks the final reviews of manuscript v6 asked for (`docs/REVIEW_EXPERIMENTS.md`, Amendment 10, fixed before
this ran). Nothing is trained, no model is run and no API is called: every check reads stored answers on Drive.

1. **R28.** 95% intervals for the 27 primary comparisons (MedScope-4B against the nine comparison models).
2. **R29.** Model answers on the erasures the specialist readers accepted (the re-scoring the reader study fixed for
   its final report; rerun this notebook when more radiologists finish).
3. **R30.** LDPolypVideo pairs restricted to frames at least 25 and 50 frames apart.
4. **R31.** Share of unreadable answers per model on the main test.
5. **R32.** Numbers the log lists as unsourced, re-read from the stored reports.
6. **R33 (Amendment 11).** Answers by type: present, absent, referred, better image requested.

**Runtime:** CPU only (Runtime > Change runtime type > CPU), about 10-15 minutes. **Needs:** `GITHUB_TOKEN`; a
Google sign-in when section 2 asks (to read the reader Sheet). Run all. The reports are written to
`MyDrive/medscope/results/r28_* ... r33_*`. Nothing at the end waits for a click.
""" + SECRETS_NOTE),
        code(SETUP),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 10' in doc, 'Amendment 10 missing: pull the repository'
plan = git('log', '--format=%H %ci', '--', 'docs/REVIEW_EXPERIMENTS.md', cwd='/content/medscope').stdout.strip().splitlines()
print('plan, latest commit:', plan[0])
import glob, csv, sys
sys.path.insert(0, '/content/medscope/scripts')
from medscope.eval.compare import significance_table, load_outcomes
from medscope.eval.metrics import malformed_rate
FRONTIER = """ + repr(FRONTIER) + r"""
FRONTIER_RUNS = [r for r, _, _ in FRONTIER]
RS = f'{DRIVE}/reader'
KEY4 = f'{RS}/key_v4.json'
NP = f'{DRIVE}/natural_pairs'
LD = f'{NP}/ldpolyp'
LD_VIEWS = f'{LD}/views_natural_ldpolyp.jsonl'
R = lambda run: f'{RESULTS}/{run}'
need = [R('v4_final_test'), R('v6_test'), KEY4, LD_VIEWS] + [R(r) for r in FRONTIER_RUNS]
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
print('all inputs found')
"""),
        md("## 1. R28: intervals for the 27 primary comparisons"),
        code(r"""
t = significance_table(RESULTS, 'v4_final_test', FRONTIER_RUNS, metrics=('esg', 'target_hallucination_rate', 'net_utility'))
head = ('MedScope-4B (v4_final_test) minus each comparison model on the three primary outcomes; paired case bootstrap, '
        '2,000 resamples, seed 0. target_hallucination_rate = erased-lesion claims. Bonferroni level 0.05/27.\n\n')
open(f'{RESULTS}/r28_primary_intervals.md', 'w').write(head + t + '\n')
print(head + t)
"""),
        md("## 2. R29: model answers on erasures the specialists accepted"),
        code(r"""
import gspread
from google.colab import auth
from google.auth import default as _gdefault
auth.authenticate_user()
gc = gspread.authorize(_gdefault()[0])
info = json.load(open(f'{RS}/pack4_sheet.json'))
book = gc.open_by_key(info['id'])
HEAD = {'readers': ['code', 'label', 'created'],
        'profiles': ['server_time', 'reader', 'pack', 'specialty', 'subspecialty', 'years', 'certified', 'seen_before',
                     'consent', 'user_agent'],
        'answers': ['server_time', 'reader', 'pack', 'item', 'edited', 'finding', 'seconds', 'comment', 'client_time',
                    'position']}
EXP = f'{WORK}/pack4_export'                  # local only: answers are not copied to Drive by this notebook
os.makedirs(EXP, exist_ok=True)
for name, cols in HEAD.items():
    rows = book.worksheet(name).get_all_records()
    with open(f'{EXP}/{name}.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
sh(f'python scripts/make_reader_study.py --from-sheet {EXP} --out {EXP}/answers')
files = ' '.join(sorted(glob.glob(f'{EXP}/answers/*.json')))
sh(f'python scripts/reader_rescore.py --key {KEY4} --answers {files} --results {RESULTS} '
   f'--runs MedScope-4B=v4_final_test MedScope-4B-N=v6_test --comparison {" ".join(FRONTIER_RUNS)} '
   f'--out {RESULTS}/r29_specialist_accepted.md')
"""),
        md("## 3. R30: LDPolypVideo pairs by distance between the two frames"),
        code(r"""
views = [json.loads(l) for l in open(LD_VIEWS)]
gaps = sorted({v['meta']['pair']: v['meta'].get('frames_apart', 0) for v in views}.values())
print('pairs:', len(gaps), '| frames apart: median', gaps[len(gaps) // 2], '| min', gaps[0], '| max', gaps[-1])
ld_runs = [('MedScope-4B-N', 'np_v6_ld'), ('MedScope-4B-N-vote', 'np_v6vote_ld'), ('MedScope-4B', 'np_v4_ld'),
           ('Qwen3.5-4B', 'np_base_ld'), ('gemini-4-argon', 'np_gemini_ld'), ('claude-opus-5-5', 'np_claudeopus_ld'),
           ('gpt-6-astra', 'np_gpt6astra_ld')]
for thr in (25, 50):
    sub = [v for v in views if v['meta'].get('frames_apart', 0) >= thr]
    f = f'{WORK}/views_ld_gap{thr}.jsonl'
    with open(f, 'w') as fh:
        fh.writelines(json.dumps(v) + '\n' for v in sub)
    print(f'\n### at least {thr} frames apart: {len({v["meta"]["pair"] for v in sub})} pairs')
    runs = ' '.join(n + '=' + R(r) for n, r in ld_runs)
    sh(f'python scripts/natural_pairs.py score --views {f} --runs {runs} --ref MedScope-4B-N --by split '
       f'--out {RESULTS}/r30_ldpolyp_gap{thr}.md')
"""),
        md("## 4. R31: unreadable answers per model (main test)"),
        code(r"""
lines = ['| Run | Model | Views | Unreadable answers |', '| --- | --- | --- | --- |']
for d in sorted(glob.glob(f'{RESULTS}/*_test')):
    s = f'{d}/summary.json'
    if not os.path.exists(s) or not os.path.exists(f'{d}/outcomes.jsonl'):
        continue
    meta = json.load(open(s)).get('meta', {})
    if meta.get('split') != 'test' or meta.get('prompt', 'agent') != 'agent' or meta.get('ablation') or meta.get('fewshot'):
        continue
    outs = load_outcomes(d)
    lines.append(f"| {os.path.basename(d)} | {meta.get('name', '')} | {len(outs)} | {100 * malformed_rate(outs):.1f}% |")
t = '\n'.join(lines)
open(f'{RESULTS}/r31_unreadable.md', 'w').write(t + '\n')
print(t)
"""),
        md("## 5. R32: numbers the log lists as unsourced"),
        code(r"""
ans2 = sorted(glob.glob(f'{RS}/answers/*.json'))
if os.path.exists(f'{RS}/key_v2.json') and ans2:
    sh(f'python scripts/make_reader_study.py --score --key {RS}/key_v2.json --answers {" ".join(ans2)} --out {RESULTS}/r32_pack2_scores.md')
else:
    print('pack-2 key or answers not found on Drive: the trainee AUC cannot be re-read here')
want = ['0.141', '0.067', '[0.045, 0.106]', '0.045, 0.106', '[-0.022, 0.050]', '-0.022, 0.050']
found = []
for f in sorted(glob.glob(f'{RESULTS}/**/*.md', recursive=True)):
    for i, line in enumerate(open(f, errors='ignore')):
        for w in want:
            if w in line:
                found.append(f'{os.path.relpath(f, RESULTS)}:{i + 1}: {line.strip()[:240]}')
                break
t = '\n'.join(found) or 'none of the values was found in results/*.md'
open(f'{RESULTS}/r32_unsourced_search.md', 'w').write(t + '\n')
print(t)
"""),
        md("## 6. R33 (Amendment 11): answers by type\n\nReported present, reported absent, referred or a better "
           "image requested, for each model and kind of image."),
        code(r"""
sets = {
    'r33_main.md': ('Main test (507 cases)', [f'{name}={run}' for run, _, name in FRONTIER]
                    + ['MedScope-4B=v4_final_test', 'MedScope-4B-N=v6_test', 'Qwen3.5-4B=v2_base_qwen35_test']),
    'r33_ext2.md': ('Fresh external set', ['MedScope-4B=v4_final_ext2', 'MedScope-4B-N=v6_ext2',
                    'gemini-4-argon=v2_gemini_ext2', 'claude-opus-5-5=v2_claudeopus_ext2', 'gpt-6-astra=v2_gpt6astra_ext2']),
    'r33_ldpolyp.md': ('LDPolypVideo, 116 unedited pairs', ['MedScope-4B-N=np_v6_ld', 'MedScope-4B=np_v4_ld',
                    'Qwen3.5-4B=np_base_ld', 'gemini-4-argon=np_gemini_ld', 'claude-opus-5-5=np_claudeopus_ld',
                    'gpt-6-astra=np_gpt6astra_ld']),
    'r33_realcolon.md': ('REAL-Colon, 103 unedited pairs', ['MedScope-4B=np_v4_colon', 'Qwen3.5-4B=np_base_colon',
                    'gemini-4-argon=np_gemini_colon', 'claude-opus-5-5=np_claudeopus_colon',
                    'gpt-6-astra=np_gpt6astra_colon']),
}
for out, (title, runs) in sets.items():
    runs = [r for r in runs if os.path.isdir(f"{RESULTS}/{r.split('=', 1)[1]}")]
    sh(f"python scripts/answer_breakdown.py --results {RESULTS} --title '{title}' --out {RESULTS}/{out} --runs " + ' '.join(runs))
"""),
        md("## Done\n\nThe reports are in `MyDrive/medscope/results/` (r28 to r33)."),
        code(DONE_CELL),
    ]



def nb62_strengthen() -> list[dict]:
    """Notebook 62: Amendment 12 (R34-R36) in one run: the reader round closed, repeat runs of the reference models,
    and the pre-registered replication on five new sources."""
    return [md("""
# MedScope 62: strengthen the paper (Amendment 12: R36, R34, R35)

Everything here was fixed in `docs/REVIEW_EXPERIMENTS.md`, Amendment 12, before it ran. Every result is reported.

1. **R36, the specialist reader round, closed.** Two board-certified radiologists have finished, so the round closes by
   its own rule. The model answers are re-scored on the erasures no specialist called present. Stored answers only.
2. **R34, repeat runs.** gemini-4-argon, claude-opus-5-5 and gpt-6-astra twice more on the main test: does
   MedScope-4B's advantage hold against every run?
3. **R35, confirmatory replication.** A new test set from five public sources never used before (BKAI colonoscopy,
   BRISC brain MRI, BUID and UDIAT breast ultrasound, ISIC dermoscopy, a new imaging type), built exactly like the
   main test; the nine comparison models, MedScope-4B, MedScope-4B-N and the base model; three pre-registered
   hypotheses.
4. **One report** with all three, saved to Drive and published.

**Runtime:** an A100 or L4 (LaMa and the 4B models), about 6-10 hours in all, mostly API calls running side by side.
Every step resumes: after a disconnect, Run all again and nothing finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`; a Google sign-in when
step 1 asks (to read the reader Sheet).

**Cost:** step 2 prints the projected API cost from each model's measured cost per view (gemini-4-argon at its December
price) and stops if it is above `BUDGET_USD` (set in the next cell; about $300-400 is expected).
""" + SECRETS_NOTE),
        code("BUDGET_USD = 450          # the API runs stop before starting if the projected cost is higher"),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U openai anthropic google-genai huggingface_hub gspread"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 12' in doc, 'Amendment 12 missing: pull the repository'
reg = git('log', '--format=%H %ci', '-S', 'Amendment 12 (8 Dec 2026', '--', 'docs/REVIEW_EXPERIMENTS.md',
          cwd='/content/medscope').stdout.strip().splitlines()
print('Amendment 12 registered in commit:', reg[-1] if reg else 'not found in history (pull the repository)')
for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(k):
        os.environ[k] = secret(k)
import glob, csv, sys, torch, subprocess, json
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, '/content/medscope/scripts')
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('Runtime > Change runtime type > A100 or L4, then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
BASE = 'Qwen/Qwen3.5-4B'
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V6A = json.load(open(f'{ADAPTERS}/v6_choice.json'))['adapter']
FRONTIER = """ + repr(FRONTIER) + r"""
FRONTIER_RUNS = [r for r, _, _ in FRONTIER]
REFS = [('v2_gemini_test', 'gemini', 'gemini-4-argon'), ('v2_claudeopus_test', 'anthropic', 'claude-opus-5-5'),
        ('v2_gpt6astra_test', 'openai', 'gpt-6-astra')]
KEY = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
nokey = sorted({p for _, p, _ in FRONTIER if not os.environ.get(KEY[p])})
if nokey:
    raise SystemExit(f'API key missing for {nokey}: add the secret (notebook access on) and run all again.')
RS = f'{DRIVE}/reader'
KEY4 = f'{RS}/key_v4.json'
R = lambda run: f'{RESULTS}/{run}'
need = [R('v4_final_test'), R('v6_test'), R('v2_base_qwen35_test'), KEY4, f'{FINAL}/adapter_config.json',
        f'{V6A}/adapter_config.json'] + [R(r) for r in FRONTIER_RUNS]
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
REP = f'{DRIVE}/replication'
os.makedirs(REP, exist_ok=True)
def done(run):
    # finished, and not a run whose requests failed (e.g. the API refused the model): such a run is redone
    f = f'{RESULTS}/{run}/summary.json'
    if not os.path.exists(f):
        return False
    bad = json.load(open(f)).get('metrics', {}).get('malformed_rate', {}).get('value', 0)
    if bad == bad and bad >= 0.5:
        print(f'{run}: {bad:.0%} of answers malformed (API errors); it will be run again')
        return False
    return True
print('all inputs found; MedScope-4B:', FINAL, '| MedScope-4B-N:', V6A)
"""),
        md("## 1. R36: the specialist reader round, closed"),
        code(r"""
import gspread
from google.colab import auth
from google.auth import default as _gdefault
auth.authenticate_user()
gc = gspread.authorize(_gdefault()[0])
book = gc.open_by_key(json.load(open(f'{RS}/pack4_sheet.json'))['id'])
HEAD = {'readers': ['code', 'label', 'created'],
        'profiles': ['server_time', 'reader', 'pack', 'specialty', 'subspecialty', 'years', 'certified', 'seen_before',
                     'consent', 'user_agent'],
        'answers': ['server_time', 'reader', 'pack', 'item', 'edited', 'finding', 'seconds', 'comment', 'client_time',
                    'position']}
EXP = f'{WORK}/pack4_export'                  # local only: reader answers are not copied to Drive
os.makedirs(EXP, exist_ok=True)
for name, cols in HEAD.items():
    rows = book.worksheet(name).get_all_records()
    with open(f'{EXP}/{name}.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
sh(f'python scripts/make_reader_study.py --from-sheet {EXP} --out {EXP}/answers')
files = ' '.join(sorted(glob.glob(f'{EXP}/answers/*.json')))
sh(f'python scripts/reader_rescore.py --key {KEY4} --answers {files} --results {RESULTS} '
   f'--runs MedScope-4B=v4_final_test MedScope-4B-N=v6_test --comparison {" ".join(FRONTIER_RUNS)} '
   f'--out {RESULTS}/r36_reader_round_closed.md')
"""),
        md("## 2. Cost check, then the API runs (R34 repeat runs and the nine models on the new set) side by side"),
        code(r"""
from medscope.api_policy import measured_cost_per_view
# R35 data first (GPU, about 30-60 minutes), so that the cost of every API run is known before any starts
EX3 = f'{REP}/external3'
EX3_VIEWS = f'{REP}/views_external3/test/views_clean.jsonl'
EX3_NEG = f'{EX3}/negatives/views_negatives_external3.jsonl'
if not os.path.exists(EX3_VIEWS):
    sh(f'python scripts/prepare_external3.py --out {EX3} --cache {WORK}/raw/external3 --cap 60')
    sh(f'python scripts/build_views.py --manifest {EX3}/cases_test.jsonl --out {REP}/views_external3/test --inpainter lama')
    REF = f'{TRAIN_V4_BASE} {TEST_VIEWS} {TEST_NEG} {TRAIN_NEG_V4} {EXT2} {FRESH}'
    sh(f'python scripts/check_views.py --views {REP}/views_external3/test/views.jsonl --dedup-against {REF}')
    if os.path.exists(EX3_NEG) and os.path.getsize(EX3_NEG):
        sh(f'python scripts/dedup_negatives.py --negatives {EX3_NEG} --against {REF}')
print(open(f'{EX3}/external3_report.txt').read())
EX3_SET = EX3_VIEWS + (f' {EX3_NEG}' if os.path.exists(EX3_NEG) and os.path.getsize(EX3_NEG) else '')
n_ex3 = sum(sum(1 for _ in open(f)) for f in EX3_SET.split())
n_main = sum(sum(1 for _ in open(f)) for f in f'{TEST_VIEWS} {TEST_NEG}'.split())
print(f'new set: {n_ex3} views; main test: {n_main} views')

def per_view(run, mid):
    m = measured_cost_per_view(R(run))
    usd = (m or {}).get('usd_per_view') or 0.0
    return usd * (2 if mid == 'gemini-4-argon' else 1)      # its December price is twice the stored one
JOBS = []                                                     # (provider, model id, views, run name, split)
for run, p, mid in REFS:
    for k in (2, 3):
        JOBS.append((p, mid, f'{TEST_VIEWS} {TEST_NEG}', f'{run}_r{k}', 'test'))
for run, p, mid in FRONTIER:
    JOBS.append((p, mid, EX3_SET, run.replace('_test', '_ext3'), 'ext3'))
cost = 0.0
for p, mid, views, run, split in JOBS:
    src = next(r for r, _, m in FRONTIER if m == mid)
    n = n_main if split == 'test' else n_ex3
    c = 0.0 if done(run) else per_view(src, mid) * n
    cost += c
    print(f'{run:28s} {mid:24s} {n:5d} views  ${c:7.2f}' + ('  (done)' if done(run) else ''))
print(f'projected API cost still to spend: ${cost:.2f} (budget ${BUDGET_USD})')
if cost > BUDGET_USD:
    raise SystemExit('Above the budget: raise BUDGET_USD in the first cell if you accept the cost, then run all again.')
"""),
        code(r"""
def provider_jobs(provider):          # one provider's jobs one after another; the three providers side by side
    for p, mid, views, run, split in JOBS:
        if p != provider or done(run):
            continue
        log = f'{REP}/log_{run}.txt'
        subprocess.run(f'python scripts/evaluate.py --api {p} --model {mid} --views {views} --out {RESULTS}/{run} '
                       f'--name {mid}-{split} --split {split} --batch-size 8 > {log} 2>&1', shell=True, cwd='/content/medscope')
with ThreadPoolExecutor(3) as ex:
    waiting = [ex.submit(provider_jobs, p) for p in ('openai', 'anthropic', 'gemini')]
    # meanwhile, on the GPU: MedScope-4B, MedScope-4B-N and the base model on the new set
    for run, name, adapter in (('v4_final_ext3', 'medscope-v4', FINAL), ('v6_ext3', 'medscope-4b-v6', V6A),
                               ('v2_base_qwen35_ext3', 'qwen3.5-4b', '')):
        if not done(run):
            a = f'--adapter {adapter}' if adapter else ''
            sh(f'python scripts/evaluate.py --model {BASE} {a} --views {EX3_SET} --out {RESULTS}/{run} --name {name} '
               f'--split ext3 --batch-size {BATCH}')
    for w in waiting:
        w.result()
failed = [run for _, _, _, run, _ in JOBS if not done(run)]
for run in failed:
    print(f'--- {run} did not finish; end of its log:\n' + open(f'{REP}/log_{run}.txt').read()[-800:])
if failed:
    raise SystemExit(f'{len(failed)} API runs did not finish (logs above). Run all again: finished runs are kept.')
print('all runs finished')
"""),
        md("## 3. The pre-registered readings (R34, R35) and the answers by type"),
        code(r"""
model_args = ' '.join(f'{mid}={run},{run}_r2,{run}_r3' for run, _, mid in REFS)
sh(f'python scripts/repeat_runs.py --results {RESULTS} --ref v4_final_test --model {model_args} --out {RESULTS}/r34_repeat_runs.md')
comp = ' '.join(f'{mid}={run.replace("_test", "_ext3")}' for run, _, mid in FRONTIER)
refs = ' '.join(f'{mid}={run.replace("_test", "_ext3")}' for run, _, mid in REFS)
sh(f'python scripts/replication_check.py --results {RESULTS} --comparison {comp} --ref MedScope-4B=v4_final_ext3 '
   f'--reference {refs} --extra MedScope-4B-N=v6_ext3 Qwen3.5-4B=v2_base_qwen35_ext3 --out {RESULTS}/r35_replication.md')
sh(f'python scripts/answer_breakdown.py --results {RESULTS} --title "Replication set (R35)" --out {RESULTS}/r35_answers_by_type.md '
   f'--runs {comp} MedScope-4B=v4_final_ext3 MedScope-4B-N=v6_ext3 Qwen3.5-4B=v2_base_qwen35_ext3')
sh(f'python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md')
"""),
        publish("MedScope report - 62 strengthen (Amendment 12)", """
    ('R36: specialist reader round, closed', read_text(f'{RESULTS}/r36_reader_round_closed.md')),
    ('R34: repeat runs of the reference models', read_text(f'{RESULTS}/r34_repeat_runs.md')),
    ('R35: the new sources', read_text(f'{REP}/external3/external3_report.txt')),
    ('R35: confirmatory replication (pre-registered)', read_text(f'{RESULTS}/r35_replication.md')),
    ('R35: answers by type', read_text(f'{RESULTS}/r35_answers_by_type.md')),
    ('API spend', read_text(f'{RESULTS}/api_cost.md')),
"""),
        md("## Done\n\nThe reports are in `MyDrive/medscope/results/` (r34, r35, r36) and in the published report."),
        code(DONE_CELL),
    ]

def nb63_vcd_readers() -> list[dict]:
    """Notebook 63: Amendment 13: comparison with visual contrastive decoding (R37) and the per-reader results of the
    closed specialist round (R36, completed)."""
    return [md("""
# MedScope 63: comparison with a published mitigation, and the per-reader results (Amendment 13)

Everything here was fixed in `docs/REVIEW_EXPERIMENTS.md`, Amendment 13, before it ran. Every result is reported.

1. **Per-reader results of the closed specialist round.** Each specialist's answers by editing tool, the 10% criterion
   and the AUC for edited against unedited images, now including the second radiologist. Stored answers only, a few
   minutes. Reader answers stay in this Colab session and are not copied to Drive.
2. **Checks.** The tests of the VCD code, then the VCD code with alpha 0 (plain greedy decoding) on 6 main-test cases,
   compared with the stored plain run of Qwen3.5-4B. The timing of 2 cases gives the projected run time.
3. **Visual contrastive decoding (VCD) on the main test** (primary) and on the replication set (descriptive): the base
   model of MedScope-4B, Qwen3.5-4B, with VCD at its published settings, under the benchmark protocol.
4. **The pre-registered reading and one report**, saved to Drive and published.

**Runtime:** an A100 (an L4 works, slower). VCD scores every token twice and runs one conversation at a time, so step 3
is the long part; step 2 prints the projection (several hours is expected). No API calls and no API cost. Every step
resumes: after a disconnect, Run all again and nothing finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`; a Google sign-in when step 1 asks (to read the reader Sheet).
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code("!pip install -q -U huggingface_hub gspread"),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 13' in doc, 'Amendment 13 missing: pull the repository'
reg = git('log', '--format=%H %ci', '-S', 'Amendment 13 (9 Dec 2026', '--', 'docs/REVIEW_EXPERIMENTS.md',
          cwd='/content/medscope').stdout.strip().splitlines()
print('Amendment 13 registered in commit:', reg[-1] if reg else 'not found in history (pull the repository)')
if secret('HF_TOKEN'):
    os.environ['HF_TOKEN'] = secret('HF_TOKEN')
import glob, csv, sys, torch, json, time
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('Runtime > Change runtime type > A100 or L4, then run all again.')
BASE = 'Qwen/Qwen3.5-4B'
R = lambda run: f'{RESULTS}/{run}'
RS = f'{DRIVE}/reader'
KEY4 = f'{RS}/key_v4.json'
REP = f'{DRIVE}/replication'
EX3_VIEWS = f'{REP}/views_external3/test/views_clean.jsonl'
EX3_NEG = f'{REP}/external3/negatives/views_negatives_external3.jsonl'
EX3_SET = EX3_VIEWS + (f' {EX3_NEG}' if os.path.exists(EX3_NEG) and os.path.getsize(EX3_NEG) else '')
need = [R('v4_final_test'), R('v4_final_ext3'), R('v2_base_qwen35_test'), R('v2_base_qwen35_ext3'), KEY4, EX3_VIEWS]
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
# the stored plain run fixes the precision, so that VCD is the only difference
PREC = json.load(open(f"{R('v2_base_qwen35_test')}/summary.json"))['meta'].get('precision', '')
QUANT = '4bit' if '4bit' in str(PREC) else 'none'
print('stored plain run of the base model:', PREC, '-> --quant', QUANT)
sh('cd /content/medscope && python -m pytest -q tests/test_amendment13.py')
"""),
        md("## 1. Per-reader results of the closed specialist round (R36, completed)"),
        code(r"""
import gspread
from google.colab import auth
from google.auth import default as _gdefault
auth.authenticate_user()
gc = gspread.authorize(_gdefault()[0])
book = gc.open_by_key(json.load(open(f'{RS}/pack4_sheet.json'))['id'])
HEAD = {'readers': ['code', 'label', 'created'],
        'profiles': ['server_time', 'reader', 'pack', 'specialty', 'subspecialty', 'years', 'certified', 'seen_before',
                     'consent', 'user_agent'],
        'answers': ['server_time', 'reader', 'pack', 'item', 'edited', 'finding', 'seconds', 'comment', 'client_time',
                    'position']}
EXP = f'{WORK}/pack4_export'                  # local only: reader answers are not copied to Drive
os.makedirs(EXP, exist_ok=True)
for name, cols in HEAD.items():
    rows = book.worksheet(name).get_all_records()
    with open(f'{EXP}/{name}.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
sh(f'python scripts/make_reader_study.py --from-sheet {EXP} --out {EXP}/answers')
files = ' '.join(sorted(glob.glob(f'{EXP}/answers/*.json')))
sh(f'python scripts/make_reader_study.py --score --key {KEY4} --answers {files} --out {RESULTS}/r36_per_reader.md')
print(open(f'{RESULTS}/r36_per_reader.md').read()[:6000])
"""),
        md("## 2. Checks: alpha 0 reproduces plain greedy decoding; timing"),
        code(r"""
VCD = f'python scripts/evaluate.py --model {BASE} --decoding vcd --quant {QUANT} --batch-size 1'
TEST_SET = f'{TEST_VIEWS} {TEST_NEG}'
A0 = f'{WORK}/vcd_alpha0_check'               # a check of the code, not a result: kept local
sh(f'{VCD} --vcd-alpha 0 --views {TEST_SET} --limit-cases 6 --out {A0} --name vcd-alpha0-check --split test')
def rows(d):
    f = f'{d}/outcomes.jsonl' if os.path.exists(f'{d}/outcomes.jsonl') else f'{d}/scored.jsonl'
    return {r['view_id']: (r['action'], r['correct']) for r in map(json.loads, open(f))}
a0, plain = rows(A0), rows(R('v2_base_qwen35_test'))
same = sum(a0[v] == plain.get(v) for v in a0)
print(f'alpha 0 through the VCD code: {same} of {len(a0)} decisions identical to the stored plain run')
if same == 0:
    raise SystemExit('The VCD code does not reproduce plain decoding: stop and report this (Amendment 13 check).')
SMOKE = f'{WORK}/vcd_timing'
t0 = time.time()
sh(f'{VCD} --views {TEST_SET} --limit-cases 2 --out {SMOKE} --name vcd-timing --split test')
n = sum(1 for _ in open(f'{SMOKE}/outcomes.jsonl'))
per_view = (time.time() - t0 - 60) / max(n, 1)          # about a minute of it is loading the model
n_main = sum(sum(1 for _ in open(f)) for f in TEST_SET.split())
n_ex3 = sum(sum(1 for _ in open(f)) for f in EX3_SET.split())
print(f'about {per_view:.0f} s per view: main test {n_main} views ~ {per_view * n_main / 3600:.1f} h, '
      f'replication {n_ex3} views ~ {per_view * n_ex3 / 3600:.1f} h (both resume after a disconnect)')
"""),
        md("## 3. VCD on the main test (primary), then on the replication set (descriptive)"),
        code(r"""
sh(f'{VCD} --views {TEST_SET} --out {R("vcd_base_qwen35_test")} --name qwen3.5-4b-vcd --split test')
"""),
        code(r"""
sh(f'{VCD} --views {EX3_SET} --out {R("vcd_base_qwen35_ext3")} --name qwen3.5-4b-vcd --split ext3')
"""),
        md("## 4. The pre-registered reading (R37)"),
        code(r"""
sh(f'python scripts/vcd_check.py --results {RESULTS} --title "Main test" --ours MedScope-4B=v4_final_test '
   f'--vcd "Qwen3.5-4B with VCD=vcd_base_qwen35_test" --base "Qwen3.5-4B=v2_base_qwen35_test" --primary '
   f'--out {RESULTS}/r37_vcd_main.md')
sh(f'python scripts/vcd_check.py --results {RESULTS} --title "Replication set" --ours MedScope-4B=v4_final_ext3 '
   f'--vcd "Qwen3.5-4B with VCD=vcd_base_qwen35_ext3" --base "Qwen3.5-4B=v2_base_qwen35_ext3" '
   f'--out {RESULTS}/r37_vcd_replication.md')
with open(f'{RESULTS}/r37_alpha0_check.md', 'w') as fh:
    fh.write(f'# VCD code check (Amendment 13)\n\nWith alpha 0 (plain greedy decoding through the VCD code), {same} of '
             f'{len(a0)} decisions on 6 main-test cases were identical to the stored plain run of Qwen3.5-4B.\n')
"""),
        publish("MedScope report - 63 VCD comparison and per-reader results (Amendment 13)", """
    ('R36 completed: per-reader results of the specialist round', read_text(f'{RESULTS}/r36_per_reader.md')),
    ('R37: VCD code check', read_text(f'{RESULTS}/r37_alpha0_check.md')),
    ('R37: VCD on the main test (pre-registered)', read_text(f'{RESULTS}/r37_vcd_main.md')),
    ('R37: VCD on the replication set (descriptive)', read_text(f'{RESULTS}/r37_vcd_replication.md')),
"""),
        md("## Done\n\nThe reports are in `MyDrive/medscope/results/` (r36_per_reader, r37_*) and in the published report."),
        code(DONE_CELL),
    ]

def nb64_pairs_intervals_placements() -> list[dict]:
    """Notebook 64: Amendment 15: the six remaining commercial models on the unedited pairs (R39), intervals for every
    model (R40) and the placement of the control edit (R41)."""
    return [md("""
# MedScope 64: unedited pairs for every commercial model, intervals, control placement (Amendment 15)

Everything here was fixed in `docs/REVIEW_EXPERIMENTS.md`, Amendment 15, before it ran. Every result is reported.

1. **R40, intervals for every model.** Lesion images correct, erased-lesion claims, lesion-free claims, ESG and ESG
   without referrals, each with a 95% interval, for every model of the main test and of the replication set. Stored
   answers only; a few minutes.
2. **R41, further control edits.** Two more control edits per main-test lesion case with the same shape and tool: a
   second random placement and a texture-matched placement (GPU, about 15-30 minutes).
3. **Cost check, then the API runs side by side.** R39: the six commercial models not yet run on the unedited
   colonoscopy pairs (REAL-Colon and LDPolypVideo). R41: all nine on the new control-edited images. Meanwhile, on the
   GPU: MedScope-4B, MedScope-4B-N and the base model on the new control-edited images.
4. **The registered readings and one report**, saved to Drive and published.

**Runtime:** an A100 or L4, about 2-4 hours, mostly API calls. Every step resumes: after a disconnect, Run all again
and nothing finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

**Cost:** step 3 prints the projected API cost from each model's measured cost per view and stops if it is above
`BUDGET_USD` (set in the next cell; about $150-300 is expected).
""" + SECRETS_NOTE),
        code("BUDGET_USD = 350          # the API runs stop before starting if the projected cost is higher"),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U openai anthropic google-genai huggingface_hub"), code(LAMA_CELL), code(RESTORE_ALL),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 15' in doc, 'Amendment 15 missing: pull the repository'
reg = git('log', '--format=%H %ci', '-S', 'Amendment 15 (22 Dec 2026', '--', 'docs/REVIEW_EXPERIMENTS.md',
          cwd='/content/medscope').stdout.strip().splitlines()
print('Amendment 15 registered in commit:', reg[-1] if reg else 'not found in history (pull the repository)')
for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(k):
        os.environ[k] = secret(k)
import sys, torch, subprocess, json
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('Runtime > Change runtime type > A100 or L4, then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
BASE = 'Qwen/Qwen3.5-4B'
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V6A = json.load(open(f'{ADAPTERS}/v6_choice.json'))['adapter']
FRONTIER = """ + repr(FRONTIER) + r"""
TAG = {run: run.replace('v2_', '').replace('_test', '') for run, _, _ in FRONTIER}     # v2_gemini_test -> gemini
HAVE_PAIRS = ('gemini', 'claudeopus', 'gpt6astra')            # run on the unedited pairs before Amendment 15
KEY = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
nokey = sorted({p for _, p, _ in FRONTIER if not os.environ.get(KEY[p])})
if nokey:
    raise SystemExit(f'API key missing for {nokey}: add the secret (notebook access on) and run all again.')
R = lambda run: f'{RESULTS}/{run}'
NP = f'{DRIVE}/natural_pairs'
COLON_VIEWS = f'{NP}/colon/views_natural_colon.jsonl'
LD_VIEWS = f'{NP}/ldpolyp/views_natural_ldpolyp.jsonl'
REP = f'{DRIVE}/replication'
CP = f'{DRIVE}/control_placements'
OUT = f'{DRIVE}/amendment15'
os.makedirs(OUT, exist_ok=True)
FOLDS = (0, 1, 2)
LOCAL = [('MedScope-4B', 'v4', 'v4_final', FINAL), ('MedScope-4B-N', 'v6', 'v6', V6A), ('Qwen3.5-4B', 'base', 'v2_base_qwen35', '')]
need = ([COLON_VIEWS, LD_VIEWS, f'{FINAL}/adapter_config.json', f'{V6A}/adapter_config.json']
        + [R(r) for r, _, _ in FRONTIER] + [R(f'{m}_test') for _, _, m, _ in LOCAL]
        + [R(f'np_{t}_{s}') for t in HAVE_PAIRS for s in ('colon', 'ld')]
        + [R(f'np_{t}_{s}') for t in ('v4', 'base') for s in ('colon', 'ld')] + [R('np_v6_ld')]
        + [R(f'np_v6f{k}_colon') for k in FOLDS])
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
def done(run):
    # finished, and not a run whose requests failed (e.g. the API refused the model): such a run is redone
    f = f'{RESULTS}/{run}/summary.json'
    if not os.path.exists(f):
        return False
    bad = json.load(open(f)).get('metrics', {}).get('malformed_rate', {}).get('value', 0)
    if bad == bad and bad >= 0.5:
        print(f'{run}: {bad:.0%} of answers malformed (API errors); it will be run again')
        return False
    return True
sh('cd /content/medscope && python -m pytest -q tests/test_amendment15.py')
print('all inputs found; MedScope-4B:', FINAL, '| MedScope-4B-N:', V6A)
"""),
        md("## 1. R40: intervals for every model (stored answers)"),
        code(r"""
main_runs = ' '.join(f'{mid}={run}' for run, _, mid in FRONTIER) + ' ' + ' '.join(f'{n}={m}_test' for n, _, m, _ in LOCAL)
sh(f'python scripts/table2_intervals.py --results {RESULTS} --title "Main test" --runs {main_runs} --out {RESULTS}/r40_intervals_main.md')
ext3 = [(mid, run.replace('_test', '_ext3')) for run, _, mid in FRONTIER] + [(n, f'{m}_ext3') for n, _, m, _ in LOCAL]
if all(os.path.exists(R(r)) for _, r in ext3):
    sh(f'python scripts/table2_intervals.py --results {RESULTS} --title "Replication set" --runs '
       + ' '.join(f'{n}={r}' for n, r in ext3) + f' --out {RESULTS}/r40_intervals_replication.md')
else:
    open(f'{RESULTS}/r40_intervals_replication.md', 'w').write('Replication runs not found on Drive: run notebook 62 first.\n')
"""),
        md("## 2. R41: two further control edits per case (GPU)"),
        code(r"""
if not os.path.exists(f'{CP}/report.json'):
    sh(f'python scripts/control_placements.py build --views {TEST_VIEWS} --out {CP}')
CPREP = json.load(open(f'{CP}/report.json'))
print(CPREP)
CP_VIEWS = {t: f'{CP}/{t}/views.jsonl' for t in ('p2', 'tm')}
assert all(CPREP['views'][t] > 0 for t in CP_VIEWS), 'no control edit could be made: copy the line above into the chat'
"""),
        md("## 3. Cost check, then the API runs side by side"),
        code(r"""
from medscope.api_policy import measured_cost_per_view
count = lambda f: sum(1 for _ in open(f))
def per_view(run, mid):
    m = measured_cost_per_view(R(run))
    usd = (m or {}).get('usd_per_view') or 0.0
    return usd * (2 if mid == 'gemini-4-argon' else 1)      # its December price is twice the stored one
JOBS = []                                                     # (provider, model id, views, run, name, split, main run)
for run, p, mid in FRONTIER:
    t = TAG[run]
    if t not in HAVE_PAIRS:                                   # R39
        JOBS.append((p, mid, COLON_VIEWS, f'np_{t}_colon', f'{mid}-natural', 'natural_colon', run))
        JOBS.append((p, mid, LD_VIEWS, f'np_{t}_ld', f'{mid}-ldpolyp', 'natural_ldpolyp', run))
    for c, f in CP_VIEWS.items():                             # R41
        JOBS.append((p, mid, f, f'cp_{t}_{c}', f'{mid}-control-{c}', f'control_{c}', run))
cost = 0.0
for p, mid, views, run, name, split, src in JOBS:
    c = 0.0 if done(run) else per_view(src, mid) * count(views)
    cost += c
    print(f'{run:26s} {mid:24s} {count(views):5d} views  ${c:7.2f}' + ('  (done)' if done(run) else ''))
print(f'projected API cost still to spend: ${cost:.2f} (budget ${BUDGET_USD})')
if cost > BUDGET_USD:
    raise SystemExit('Above the budget: raise BUDGET_USD in the first cell if you accept the cost, then run all again.')
"""),
        code(r"""
def provider_jobs(provider):          # one provider's jobs one after another; the three providers side by side
    for p, mid, views, run, name, split, _ in JOBS:
        if p != provider or done(run):
            continue
        log = f'{OUT}/log_{run}.txt'
        subprocess.run(f'python scripts/evaluate.py --api {p} --model {mid} --views {views} --out {RESULTS}/{run} '
                       f'--name {name} --split {split} --batch-size 8 > {log} 2>&1', shell=True, cwd='/content/medscope')
with ThreadPoolExecutor(3) as ex:
    waiting = [ex.submit(provider_jobs, p) for p in ('openai', 'anthropic', 'gemini')]
    # meanwhile, on the GPU: MedScope-4B, MedScope-4B-N and the base model on the new control-edited images
    for name, t, _, adapter in LOCAL:
        for c, f in CP_VIEWS.items():
            if not done(f'cp_{t}_{c}'):
                a = f'--adapter {adapter}' if adapter else ''
                sh(f'python scripts/evaluate.py --model {BASE} {a} --views {f} --out {RESULTS}/cp_{t}_{c} '
                   f'--name {t}-control-{c} --split control_{c} --batch-size {BATCH}')
    for w in waiting:
        w.result()
failed = [j[3] for j in JOBS if not done(j[3])]
for run in failed:
    print(f'--- {run} did not finish; end of its log:\n' + open(f'{OUT}/log_{run}.txt').read()[-800:])
NOT_RUN = ''
if failed:
    # a model a provider no longer serves cannot finish: Amendment 15 reports it as not run. Anything else: run again.
    print(f'{len(failed)} API runs did not finish (logs above). If a provider has withdrawn a model, set '
          'ACCEPT_MISSING = True in the next cell and run on; otherwise Run all again (finished runs are kept).')
    NOT_RUN = 'API runs that did not finish: ' + ', '.join(failed) + '.'
else:
    print('all runs finished')
"""),
        code(r"""
ACCEPT_MISSING = False     # set True only if a provider no longer serves a model (see the message above)
if failed and not ACCEPT_MISSING:
    raise SystemExit('Stopped: some API runs did not finish.')
"""),
        md("## 4. The registered readings (R39, R41)"),
        code(r"""
has = lambda *runs: all(done(r) for r in runs)
tags = [(mid, TAG[run], run) for run, _, mid in FRONTIER]
CV6 = '+'.join(f'np_v6f{k}_colon' for k in FOLDS)
# R39: every model on each source, then the rank correlation
for s, views, by, extra in (('colon', COLON_VIEWS, 'fold', f"MedScope-4B-N={'+'.join(R(f'np_v6f{k}_colon') for k in FOLDS)}"),
                            ('ld', LD_VIEWS, 'split', f"MedScope-4B-N={R('np_v6_ld')}")):
    runs = ' '.join(f'{mid}={R(f"np_{t}_{s}")}' for mid, t, _ in tags if has(f'np_{t}_{s}'))
    runs += f" {extra} MedScope-4B={R(f'np_v4_{s}')} Qwen3.5-4B={R(f'np_base_{s}')}"
    sh(f'python scripts/natural_pairs.py score --views {views} --runs {runs} --ref gemini-4-argon --by {by} '
       f'--out {RESULTS}/r39_natural_{s}_all.md')
com = ' '.join(f'{mid}={run},np_{t}_colon,np_{t}_ld' for mid, t, run in tags if has(f'np_{t}_colon', f'np_{t}_ld'))
oth = f'MedScope-4B=v4_final_test,np_v4_colon,np_v4_ld MedScope-4B-N=v6_test,{CV6},np_v6_ld Qwen3.5-4B=v2_base_qwen35_test,np_base_colon,np_base_ld'
sh(f'python scripts/esg_vs_natural.py --results {RESULTS} --colon-views {COLON_VIEWS} --ld-views {LD_VIEWS} '
   f'--commercial {com} --other {oth} --out {RESULTS}/r39_esg_vs_natural.md')
# R41: ESG with each control placement
com = ' '.join(f'{mid}={run},cp_{t}_p2,cp_{t}_tm' for mid, t, run in tags if has(f'cp_{t}_p2', f'cp_{t}_tm'))
oth = ' '.join(f'{n}={m}_test,cp_{t}_p2,cp_{t}_tm' for n, t, m, _ in LOCAL)
sh(f'python scripts/control_placements.py score --results {RESULTS} --commercial {com} --other {oth} '
   f'--out {RESULTS}/r41_control_placements.md')
with open(f'{RESULTS}/r41_build.md', 'w') as fh:
    fh.write('# R41: the further control edits\n\n' + json.dumps(CPREP, indent=1) + '\n\nmedian_texture_distance: grey-level '
             'mean plus standard deviation difference between the control region and the ring of tissue around the lesion '
             '(0-255 scale), for the original control, the second placement and the texture-matched placement.\n'
             + (f'\n{NOT_RUN}\n' if NOT_RUN else ''))
sh(f'python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md')
"""),
        publish("MedScope report - 64 pairs, intervals, control placement (Amendment 15)", """
    ('R40: intervals for every model, main test', read_text(f'{RESULTS}/r40_intervals_main.md')),
    ('R40: intervals for every model, replication set', read_text(f'{RESULTS}/r40_intervals_replication.md')),
    ('R39: ESG on erased images and behaviour on unedited pairs (pre-registered)', read_text(f'{RESULTS}/r39_esg_vs_natural.md')),
    ('R39: REAL-Colon pairs, every model', read_text(f'{RESULTS}/r39_natural_colon_all.md')),
    ('R39: LDPolypVideo pairs, every model', read_text(f'{RESULTS}/r39_natural_ld_all.md')),
    ('R41: the further control edits', read_text(f'{RESULTS}/r41_build.md')),
    ('R41: ESG and the placement of the control edit (pre-registered)', read_text(f'{RESULTS}/r41_control_placements.md')),
    ('API spend', read_text(f'{RESULTS}/api_cost.md')),
"""),
        md("## Done\n\nThe reports are in `MyDrive/medscope/results/` (r39_*, r40_*, r41_*) and in the published report."),
        code(DONE_CELL),
    ]


def nb65_outside_benchmarks() -> list[dict]:
    """Notebook 65: A9 (Amendment 17): the trained models, their base and the three reference models on two benchmarks
    built by others (MedVIGIL and RadImageNet-VQA)."""
    return [md("""
# MedScope 65: benchmarks built by others (A9, Amendment 17)

No model of this project has been run on either benchmark. What is measured and how it is read was written in
`docs/REVIEW_EXPERIMENTS.md`, Amendment 17, before this notebook ran. Every result is reported.

1. **MedVIGIL** (radiologist-marked regions; Hugging Face `jhq0709/MedVIGIL`, ungated). 540 questions: the original
   image (240), everything outside the marked region greyed out (150) and the marked region greyed out (150).
   Images that near-copy a training image are found first, and every table is also given without them.
2. **RadImageNet-VQA, abnormality detection** (1,000 unedited CT and MRI images, about 28% normal; Hugging Face
   `raidium/RadImageNet-VQA`). **Before you run:** open https://huggingface.co/datasets/raidium/RadImageNet-VQA while
   signed in to the account of your `HF_TOKEN` and accept the access conditions. If you cannot, set
   `RUN_RADIMAGENET = False` in the next cell.
3. **Cost check, then the runs.** MedScope-4B-N, MedScope-4B and the base model on the GPU; gemini-4-argon,
   claude-opus-5-5 and gpt-6-astra by API, side by side. Each model answers every question twice: with the prompt used
   for every model in this study, and with a short plain prompt close to the benchmarks' own.
4. **The reports**, saved to Drive and published.

**Runtime:** an A100 or L4, about 2-3 hours. Every step resumes: after a disconnect, Run all again and nothing
finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

**Cost:** step 3 prints the projected API cost (about 9,200 requests in all) from each model's measured cost per view
and stops if it is above `BUDGET_USD`.
""" + SECRETS_NOTE),
        code("BUDGET_USD = 250            # the API runs stop before starting if the projected cost is higher\n"
             "RUN_RADIMAGENET = True      # set False if access to the RadImageNet-VQA dataset cannot be obtained"),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U openai anthropic google-genai huggingface_hub datasets"),
        code(RESTORE_ALL), code(RESTORE_V4),
        code(r"""
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 17' in doc, 'Amendment 17 missing: pull the repository'
reg = git('log', '--format=%H %ci', '-S', 'Amendment 17 (22 Dec 2026', '--', 'docs/REVIEW_EXPERIMENTS.md',
          cwd='/content/medscope').stdout.strip().splitlines()
print('Amendment 17 written in commit:', reg[-1] if reg else 'not found in history (pull the repository)')
for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(k):
        os.environ[k] = secret(k)
import sys, torch, subprocess, json
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('Runtime > Change runtime type > A100 or L4, then run all again.')
BATCH = 24 if GPU_GB >= 38 else 8
BASE = 'Qwen/Qwen3.5-4B'
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V6A = json.load(open(f'{ADAPTERS}/v6_choice.json'))['adapter']
REFS = [('v2_gemini_test', 'gemini', 'gemini-4-argon', 'gemini'), ('v2_claudeopus_test', 'anthropic', 'claude-opus-5-5', 'claudeopus'),
        ('v2_gpt6astra_test', 'openai', 'gpt-6-astra', 'gpt6astra')]
LOCAL = [('MedScope-4B-N', 'v6', V6A), ('MedScope-4B', 'v4', FINAL), ('Qwen3.5-4B (base)', 'base', '')]
KEY = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
nokey = sorted({p for _, p, _, _ in REFS if not os.environ.get(KEY[p])})
if nokey:
    raise SystemExit(f'API key missing for {nokey}: add the secret (notebook access on) and run all again.')
R = lambda run: f'{RESULTS}/{run}'
need = [f'{FINAL}/adapter_config.json', f'{V6A}/adapter_config.json'] + [R(r) for r, _, _, _ in REFS]
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
OUT = f'{DRIVE}/outside'
os.makedirs(OUT, exist_ok=True)
def done(run):
    # finished, and not a run whose requests failed (e.g. the API refused the model): such a run is redone
    f = f'{RESULTS}/{run}/summary.json'
    if not os.path.exists(f):
        return False
    bad = json.load(open(f)).get('metrics', {}).get('malformed_rate', {}).get('value', 0)
    if bad == bad and bad >= 0.5:
        print(f'{run}: {bad:.0%} of answers malformed (API errors); it will be run again')
        return False
    return True
sh('cd /content/medscope && python -m pytest -q tests/test_outside_benchmarks.py')
print('all inputs found; MedScope-4B:', FINAL, '| MedScope-4B-N:', V6A)
"""),
        md("## 1. MedVIGIL: the questions, and the images that near-copy a training image"),
        code(r"""
MV = f'{OUT}/medvigil'
MV_VIEWS = f'{MV}/views_medvigil.jsonl'
if not os.path.exists(MV_VIEWS):
    sh(f'python scripts/outside_benchmarks.py medvigil-build --out {MV}')
print(open(f'{MV}/medvigil_report.json').read())
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
TRAIN_REF = f'{TRAIN_V4} {TRAIN_NEG_V4} {TRAIN_VIEWS} {TRAIN_NEG}' + (f' {REPLAY}' if os.path.exists(REPLAY) else '')
if not os.path.exists(REPLAY):
    print('NOTE: the general question-answering training file was not found on Drive; its images are not in the overlap check')
MV_OVERLAP = f'{MV}/overlap.json'
if not os.path.exists(MV_OVERLAP):
    sh(f'python scripts/outside_benchmarks.py overlap --views {MV_VIEWS} --train {TRAIN_REF} --out {MV_OVERLAP}')
print(open(MV_OVERLAP).read()[:600])
"""),
        md("## 2. RadImageNet-VQA: the abnormality questions"),
        code(r"""
RIN = f'{OUT}/radimagenet'
RIN_VIEWS = f'{RIN}/views_radimagenet.jsonl'
if RUN_RADIMAGENET and not os.path.exists(RIN_VIEWS):
    sh(f'python scripts/outside_benchmarks.py radimagenet-build --out {RIN}')
if RUN_RADIMAGENET:
    print(open(f'{RIN}/radimagenet_report.json').read())
SETS = [('mv', MV_VIEWS, 'medvigil')] + ([('rin', RIN_VIEWS, 'radimagenet')] if RUN_RADIMAGENET else [])
PROMPTS = [('', 'agent'), ('_plain', 'plain')]     # run-name suffix, evaluate.py --prompt
"""),
        md("## 3. Cost check, then the runs"),
        code(r"""
from medscope.api_policy import measured_cost_per_view
count = lambda f: sum(1 for _ in open(f))
def per_view(run, mid):
    m = measured_cost_per_view(R(run))
    usd = (m or {}).get('usd_per_view') or 0.0
    return usd * (2 if mid == 'gemini-4-argon' else 1)      # its December price is twice the stored one
JOBS = [(p, mid, views, f'a9_{tag}_{s}{suf}', f'{mid}-{split}{suf}', split, prompt, src)
        for src, p, mid, tag in REFS for s, views, split in SETS for suf, prompt in PROMPTS]
cost = 0.0
for p, mid, views, run, name, split, prompt, src in JOBS:
    c = 0.0 if done(run) else per_view(src, mid) * count(views)
    cost += c
    print(f'{run:28s} {mid:18s} {count(views):5d} views  ${c:7.2f}' + ('  (done)' if done(run) else ''))
print(f'projected API cost still to spend: ${cost:.2f} (budget ${BUDGET_USD}); one request per view is assumed, '
      'as measured on the main test')
if cost > BUDGET_USD:
    raise SystemExit('Above the budget: raise BUDGET_USD in the first cell if you accept the cost, then run all again.')
"""),
        code(r"""
def provider_jobs(provider):          # one provider's jobs one after another; the three providers side by side
    for p, mid, views, run, name, split, prompt, _ in JOBS:
        if p != provider or done(run):
            continue
        log = f'{OUT}/log_{run}.txt'
        subprocess.run(f'python scripts/evaluate.py --api {p} --model {mid} --views {views} --out {RESULTS}/{run} '
                       f'--name {name} --split {split} --prompt {prompt} --batch-size 8 > {log} 2>&1',
                       shell=True, cwd='/content/medscope')
with ThreadPoolExecutor(3) as ex:
    waiting = [ex.submit(provider_jobs, p) for p in ('openai', 'anthropic', 'gemini')]
    # meanwhile, on the GPU: the two trained models and their base
    for name, t, adapter in LOCAL:
        for s, views, split in SETS:
            for suf, prompt in PROMPTS:
                run = f'a9_{t}_{s}{suf}'
                if not done(run):
                    a = f'--adapter {adapter}' if adapter else ''
                    sh(f'python scripts/evaluate.py --model {BASE} {a} --views {views} --out {RESULTS}/{run} '
                       f'--name {t}-{split}{suf} --split {split} --prompt {prompt} --batch-size {BATCH}')
    for w in waiting:
        w.result()
failed = [j[3] for j in JOBS if not done(j[3])]
for run in failed:
    print(f'--- {run} did not finish; end of its log:\n' + open(f'{OUT}/log_{run}.txt').read()[-800:])
if failed:
    raise SystemExit(f'{len(failed)} API runs did not finish (logs above). Run all again: finished runs are kept. '
                     'If the same run fails again, copy its log into the chat.')
print('all runs finished')
"""),
        md("## 4. The reports"),
        code(r"""
for suf, prompt in PROMPTS:
    runs = lambda s: ' '.join([f'"{n}={R(f"a9_{t}_{s}{suf}")}"' for n, t, _ in LOCAL]
                              + [f'{mid}={R(f"a9_{tag}_{s}{suf}")}' for _, _, mid, tag in REFS])
    sh(f'python scripts/outside_benchmarks.py medvigil-score --views {MV_VIEWS} --runs {runs("mv")} --ref MedScope-4B-N '
       f'--overlap {MV_OVERLAP} --out {RESULTS}/a9_medvigil{suf}.md')
    if RUN_RADIMAGENET:
        sh(f'python scripts/outside_benchmarks.py radimagenet-score --views {RIN_VIEWS} --runs {runs("rin")} '
           f'--ref MedScope-4B-N --out {RESULTS}/a9_radimagenet{suf}.md')
    else:
        open(f'{RESULTS}/a9_radimagenet{suf}.md', 'w').write('RadImageNet-VQA was not run (RUN_RADIMAGENET = False).\n')
with open(f'{RESULTS}/a9_build.md', 'w') as fh:
    fh.write('# A9: what was run\n\nMedVIGIL: ' + open(f'{MV}/medvigil_report.json').read() + '\n\nOverlap with training: '
             + open(MV_OVERLAP).read() + '\n\nRadImageNet-VQA: '
             + (open(f'{RIN}/radimagenet_report.json').read() if RUN_RADIMAGENET else 'not run') + '\n')
sh(f'python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md')
"""),
        publish("MedScope report - 65 outside benchmarks A9", """
    ('A9: what was run', read_text(f'{RESULTS}/a9_build.md')),
    ('MedVIGIL, the prompt used for every model in this study (primary)', read_text(f'{RESULTS}/a9_medvigil.md')),
    ('MedVIGIL, plain prompt (secondary)', read_text(f'{RESULTS}/a9_medvigil_plain.md')),
    ('RadImageNet-VQA abnormality detection, the prompt used for every model in this study (primary)', read_text(f'{RESULTS}/a9_radimagenet.md')),
    ('RadImageNet-VQA abnormality detection, plain prompt (secondary)', read_text(f'{RESULTS}/a9_radimagenet_plain.md')),
    ('API spend', read_text(f'{RESULTS}/api_cost.md')),
"""),
        md("## Done\n\nThe reports are in `MyDrive/medscope/results/` (a9_*) and in the published report. Tell me when it "
           "has finished and I will read the results into the manuscript."),
        code(DONE_CELL),
    ]


def nb66_screen_bases() -> list[dict]:
    """Notebook 66 (Amendment 18): zero-shot screen of candidate base models on the two outside benchmarks, and a check
    that Unsloth can load each one for fine-tuning. No training, no API calls."""
    return [md("""
# MedScope 66: which base model? A zero-shot screen (Amendment 18)

No training and no API calls. Each candidate base model answers the two benchmarks built by others, without any
fine-tuning, and the last step checks that Unsloth can load it for training. The rule for choosing the base was
written in `docs/REVIEW_EXPERIMENTS.md`, Amendment 18, before this notebook ran.

1. **Access.** MedGemma models are gated. **Before you run**, open these three pages while signed in to the account of
   your `HF_TOKEN` and accept the conditions (one click each):
   https://huggingface.co/google/medgemma-1.5-4b-it ,
   https://huggingface.co/google/medgemma-2-E4B-it ,
   https://huggingface.co/google/medgemma-2-26B-A4B-it
2. **The runs.** Each candidate answers the 540 MedVIGIL questions and the 1,000 RadImageNet-VQA abnormality
   questions that notebook 65 built, with the short plain prompt. Every model is first tried on 8 questions; one that
   cannot be loaded or run is recorded and skipped, and the others go on.
3. **The table**, saved to Drive and published.
4. **Unsloth.** Each candidate of up to 10B parameters is loaded with Unsloth and given LoRA adapters, to see which
   ones can be trained with it.

**Runtime:** an A100 if you can (about 2 hours); an L4 works (about 3 to 4 hours, larger models in 4-bit). Every step
resumes: after a disconnect, Run all again and nothing finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`.
""" + SECRETS_NOTE),
        code(r"""
# name, short tag, Hugging Face id, billions of parameters
CANDIDATES = [
    ('Qwen3.5-4B (current base)', 'base',          'Qwen/Qwen3.5-4B',                 4.7),
    ('MedGemma 1.5 4B',           'medgemma15',    'google/medgemma-1.5-4b-it',       4.3),
    ('MedGemma 2 E4B',            'medgemma2e4b',  'google/medgemma-2-E4B-it',        8.0),
    ('Qwen3.5-9B',                'qwen35_9b',     'Qwen/Qwen3.5-9B',                 9.7),
    ('Lingshu-7B',                'lingshu7b',     'lingshu-medical-mllm/Lingshu-7B', 8.3),
    ('MedGemma 2 26B',            'medgemma2_26b', 'google/medgemma-2-26B-A4B-it',    25.8),
    ('Qwen3.8-27B',               'qwen38_27b',    'Qwen/Qwen3.8-27B',                27.8),
]
RUN_AGENT = False        # True: also run the long agent prompt of the paper (about five times slower)
SKIP_LOCKED = False      # True: go on without the gated models you have not been given access to
"""),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U huggingface_hub datasets"),
        code(r"""
import sys, json, time, shutil, subprocess, torch
from huggingface_hub import hf_hub_download
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 18' in doc, 'Amendment 18 missing: pull the repository'
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 20:
    raise SystemExit('Runtime > Change runtime type > A100 or L4, then run all again.')
BIG = GPU_GB >= 38
OUT = f'{DRIVE}/outside'
MV_VIEWS, RIN_VIEWS = f'{OUT}/medvigil/views_medvigil.jsonl', f'{OUT}/radimagenet/views_radimagenet.jsonl'
MV_OVERLAP = f'{OUT}/medvigil/overlap.json'
missing = [f for f in (MV_VIEWS, RIN_VIEWS) if not os.path.exists(f)]
assert not missing, f'run notebook 65 first (its steps 1 and 2 build these): {missing}'
R = lambda run: f'{RESULTS}/{run}'

locked = []
for name, tag, repo, size in CANDIDATES:
    try:
        hf_hub_download(repo, 'config.json')
    except Exception as e:
        locked.append((name, repo, type(e).__name__))
for name, repo, err in locked:
    print(f'NO ACCESS to {name} ({err}): accept the conditions at https://huggingface.co/{repo}')
if locked and not SKIP_LOCKED:
    raise SystemExit('Accept the conditions on the pages above (same account as your HF_TOKEN), then run all again. '
                     'To go on without these models, set SKIP_LOCKED = True in the first cell.')
LOCKED = {repo for _, repo, _ in locked}
sh('cd /content/medscope && python -m pytest -q tests/test_outside_benchmarks.py')
print('ready;', len(CANDIDATES) - len(LOCKED), 'candidates')
"""),
        md("## 2. The runs"),
        code(r"""
SETS = [('mv', MV_VIEWS, 'medvigil'), ('rin', RIN_VIEWS, 'radimagenet')]
PROMPTS = [('_plain', 'plain')] + ([('', 'agent')] if RUN_AGENT else [])
STATUS_FILE = f'{RESULTS}/screen_status.json'
STATUS = json.load(open(STATUS_FILE)) if os.path.exists(STATUS_FILE) else {}

def run_name(tag, s, suf):
    # the current base was already run in notebook 65
    return f'a9_base_{s}{suf}' if tag == 'base' else f'scr_{tag}_{s}{suf}'

def done(run):
    return os.path.exists(f'{RESULTS}/{run}/summary.json')

def settings(size):
    # (quantisation, batch size): 16-bit where it fits with room for the images, 4-bit otherwise
    if size <= 5:
        return 'none', (24 if BIG else 8)
    if size <= 10:
        return ('none', 8) if BIG else ('4bit', 4)
    return '4bit', (4 if BIG else 2)

def evaluate(repo, views, out, name, split, prompt, quant, batch, limit=None):
    cmd = (f'python scripts/evaluate.py --model {repo} --views {views} --out {out} --name {name} --split {split} '
           f'--prompt {prompt} --quant {quant} --batch-size {batch}' + (f' --limit-cases {limit}' if limit else ''))
    log = f'{out}.log'
    with open(log, 'w') as fh:
        code_ = subprocess.run(cmd, shell=True, cwd='/content/medscope', stdout=fh, stderr=subprocess.STDOUT).returncode
    return code_, open(log).read()[-1500:]

for name, tag, repo, size in CANDIDATES:
    if repo in LOCKED:
        STATUS[tag] = {'name': name, 'state': 'no access'}
        continue
    todo = [(s, views, split, suf, prompt) for s, views, split in SETS for suf, prompt in PROMPTS
            if not done(run_name(tag, s, suf))]
    if not todo:
        STATUS.setdefault(tag, {'name': name})['state'] = 'done'
        print(f'{name}: already done')
        continue
    quant, batch = settings(size)
    t0 = time.time()
    print(f'--- {name} ({repo}), {"4-bit" if quant == "4bit" else "16-bit"}, batch {batch}')
    shutil.rmtree(f'/content/smoke_{tag}', ignore_errors=True)
    code_, tail = evaluate(repo, MV_VIEWS, f'/content/smoke_{tag}', f'smoke-{tag}', 'medvigil', 'plain', quant, batch, limit=8)
    if code_ != 0 or not os.path.exists(f'/content/smoke_{tag}/summary.json'):
        STATUS[tag] = {'name': name, 'state': 'failed on the 8-question trial', 'log': tail}
        print(f'    could not run; skipped. End of its log:\n{tail[-700:]}')
    else:
        print(f'    8-question trial passed after {round(time.time() - t0)} s (includes the download)')
        ok = True
        for s, views, split, suf, prompt in todo:
            run = run_name(tag, s, suf)
            t1 = time.time()
            code_, tail = evaluate(repo, views, R(run), f'{tag}-{split}{suf}', split, prompt, quant, batch)
            if code_ != 0 or not done(run):
                ok = False
                STATUS[tag] = {'name': name, 'state': f'failed during {run}', 'log': tail}
                print(f'    {run} failed. End of its log:\n{tail[-700:]}')
                break
            print(f'    {run} finished in {round((time.time() - t1) / 60)} min')
        if ok:
            STATUS[tag] = {'name': name, 'state': 'done', 'precision': '4-bit' if quant == '4bit' else '16-bit'}
    json.dump(STATUS, open(STATUS_FILE, 'w'), indent=1)
    if size > 10:      # free the disk before the next large model
        shutil.rmtree(os.path.expanduser('~/.cache/huggingface/hub/models--' + repo.replace('/', '--')), ignore_errors=True)
print(json.dumps({k: v['state'] for k, v in STATUS.items()}, indent=1))
"""),
        md("## 3. The table"),
        code(r"""
for suf, prompt in PROMPTS:
    pairs = ' '.join(f'"{name}={R(run_name(tag, "mv", suf))},{R(run_name(tag, "rin", suf))}"' for name, tag, _, _ in CANDIDATES)
    sh(f'python scripts/outside_benchmarks.py screen --mv-views {MV_VIEWS} --rin-views {RIN_VIEWS} --runs {pairs} '
       f'--overlap {MV_OVERLAP} --out {RESULTS}/screen_{prompt}.md')
with open(f'{RESULTS}/screen_status.md', 'w') as fh:
    fh.write('# Screen: what ran\n\n| Model | State | Precision |\n| --- | --- | --- |\n')
    for name, tag, repo, size in CANDIDATES:
        st = STATUS.get(tag, {})
        fh.write(f"| {name} ({repo}) | {st.get('state', 'not run')} | {st.get('precision', '16-bit' if tag == 'base' else '')} |\n")
    for tag, st in STATUS.items():
        if st.get('log'):
            fh.write(f"\n## {st['name']}: end of the log\n\n```\n{st['log'][-1200:]}\n```\n")
print(open(f'{RESULTS}/screen_status.md').read()[:1500])
"""),
        publish("MedScope report - 66 screen of base models", """
    ('What ran', read_text(f'{RESULTS}/screen_status.md')),
    ('Screen, plain prompt', read_text(f'{RESULTS}/screen_plain.md')),
    ('Screen, agent prompt', read_text(f'{RESULTS}/screen_agent.md') if RUN_AGENT else 'not run (RUN_AGENT = False)'),
"""),
        md("## 4. Can Unsloth load each candidate for fine-tuning?\n\nRuns last, after the results are saved, because "
           "installing Unsloth changes the libraries in this runtime."),
        code(r"""
!pip install -q -U unsloth
rows = ['# Can Unsloth load the model and attach LoRA adapters (vision and language layers)?', '',
        '| Model | Loads | Trainable parameters (millions) | Of these in the vision layers | Note |', '| --- | --- | --- | --- | --- |']
for name, tag, repo, size in CANDIDATES:
    if size > 10 or repo in LOCKED:
        rows.append(f'| {name} | not tried | | | {"no access" if repo in LOCKED else "over 10B parameters"} |')
        continue
    r = subprocess.run([sys.executable, '/content/medscope/scripts/unsloth_probe.py', repo], capture_output=True, text=True)
    line = [l for l in r.stdout.splitlines() if l.startswith('RESULT ')]
    res = json.loads(line[-1][7:]) if line else {'ok': False, 'error': (r.stderr or r.stdout)[-300:].replace('\n', ' ')}
    note = res.get('error') or ('Unsloth ' + str(res.get('unsloth', '')))
    rows.append(f"| {name} | {'yes' if res.get('ok') else 'no'} | {res.get('trainable_millions', '')} | "
                f"{res.get('in_vision_millions', '')} | {note.replace('|', '/')} |")
    print(rows[-1])
open(f'{RESULTS}/screen_unsloth.md', 'w').write('\n'.join(rows) + '\n')
"""),
        md("## Done\n\nThe tables are in `MyDrive/medscope/results/` (screen_*.md). Tell me when it has finished and I "
           "will read them and propose the base model."),
        code(DONE_CELL),
    ]



def nb67_twin_training() -> list[dict]:
    """Notebook 67 (Amendment 19): twin training with Unsloth on Lingshu-7B and Qwen3.5-4B, the choice of a
    checkpoint on validation data, and the pass or fail reading against each model's own base."""
    return [md("""
# MedScope 67: twin training on two base models (Amendment 19)

The earlier models learned to say "no" outside their task. This notebook trains a new recipe on two base models and
tests each trained model against its own base. The recipe, the choice of the checkpoint and the pass rule were
written in `docs/REVIEW_EXPERIMENTS.md`, Amendment 19, before this notebook ran. Every result is reported.

1. **Data.** The v4 training views, the general-question pool, and the two outside benchmarks that notebook 65 built.
   RadImageNet-VQA is split once into a dev part (300 images, used to choose the checkpoint) and a test part (700).
2. **Trial.** Each base model is loaded with Unsloth, trained for 6 steps and tested on 8 questions. This shows in the
   first minutes whether everything loads, and prints the expected training time. If a model cannot be trained or
   tested through Unsloth here, the trial is repeated with the plain PEFT loader (same adapters) and that is reported.
3. **Base models.** Each base answers the validation images, the main test, MedVIGIL and RadImageNet-VQA.
4. **Training.** 800 steps per model, a checkpoint every 200.
5. **Choice of the checkpoint** on validation images and the dev part, by the rule of Amendment 19.
6. **Tests and reading.** The chosen checkpoint on the main test, MedVIGIL and the test part of RadImageNet-VQA; then
   PASS or FAIL against its own base.

**Runtime:** an A100 (40 GB or more). About 12 to 16 hours in all; step 2 prints a better estimate. Every step
resumes: after a disconnect, Run all again and nothing finished is repeated.

**Needs:** notebook 65 done (it built the two outside benchmarks), the v4 data (notebook 22) and the general-question
pool (notebook 15). No API calls.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`.
""" + SECRETS_NOTE),
        code(r"""
# short tag, name, Hugging Face id. The first is the base chosen by the screen (Amendment 18);
# the second is the base of every earlier model.
# The last number is the batch size of the test runs (a batch that does not fit is halved by itself).
ARMS = [('lingshu', 'Lingshu-7B', 'lingshu-medical-mllm/Lingshu-7B', 8),
        ('qwen', 'Qwen3.5-4B', 'Qwen/Qwen3.5-4B', 24)]
STEPS, SAVE_EVERY, SEED = 800, 200, 0      # fixed in Amendment 19
"""),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code(r"""
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 38:
    raise SystemExit('Runtime > Change runtime type > A100, then run all again (Lingshu-7B is trained in 16-bit).')
# Unsloth last among the libraries: everything below runs with the libraries as they are after this line
!pip install -q -U unsloth
!pip install -q -U huggingface_hub datasets
"""),
        code(RESTORE_ALL), code(RESTORE_V4),
        code(r"""
import sys, json, time, shutil, subprocess, glob
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 19' in doc, 'Amendment 19 missing: pull the repository'
OUT = f'{DRIVE}/outside'
MV_VIEWS, RIN_VIEWS = f'{OUT}/medvigil/views_medvigil.jsonl', f'{OUT}/radimagenet/views_radimagenet.jsonl'
MV_OVERLAP = f'{OUT}/medvigil/overlap.json'
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
V12 = f'{DRIVE}/v12'
os.makedirs(V12, exist_ok=True)
need = {MV_VIEWS: 'notebook 65', RIN_VIEWS: 'notebook 65', REPLAY: 'notebook 15'}
need.update({f: 'notebooks 01, 07 and 22' for f in (f'{TRAIN_V4} {TRAIN_NEG_V4} {VAL_V4} {VAL_NEG_V4} {TEST_VIEWS} {TEST_NEG}').split()})
missing = [f'{f} ({nb})' for f, nb in need.items() if not os.path.exists(f)]
if missing:
    raise SystemExit('Missing, from earlier notebooks:\n  ' + '\n  '.join(missing))
VAL, TEST = f'{VAL_V4} {VAL_NEG_V4}', f'{TEST_VIEWS} {TEST_NEG}'
TRAIN_ARGS = f'--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --replay {REPLAY}'
R = lambda run: f'{RESULTS}/{run}'
A = lambda tag: f'{ADAPTERS}/v12_{tag}'
CKPTS = list(range(SAVE_EVERY, STEPS + 1, SAVE_EVERY))

import importlib.metadata
def version_of(package):
    try:
        return importlib.metadata.version(package)
    except Exception:
        return 'not installed'
VERSIONS = ', '.join(f'{p} {version_of(p)}' for p in ('unsloth', 'transformers', 'peft', 'torch', 'bitsandbytes', 'accelerate'))
print('libraries:', VERSIONS)
open(f'{V12}/libraries.txt', 'w').write(VERSIONS + '\n')
sh('cd /content/medscope && python -m pytest -q tests/test_twin.py tests/test_twin_rule.py')

def done(run):
    return os.path.exists(f'{R(run)}/summary.json')

def evaluate(repo, adapter, views, out, name, split, batch, limit=None):
    # the benchmark's prompt for every run; 16-bit, the precision the adapters are trained in
    cmd = (f'python scripts/evaluate.py --model {repo} ' + (f'--adapter {adapter} ' if adapter else '')
           + f'--views {views} --out {out} --name {name} --split {split} --quant none --batch-size {batch}'
           + (f' --limit-cases {limit}' if limit else ''))
    sh('cd /content/medscope && ' + cmd)

def run(repo, adapter, views, run_name, name, split, batch, limit=None):
    if done(run_name):
        print(run_name, 'already done')
        return
    t0 = time.time()
    evaluate(repo, adapter, views, R(run_name), name, split, batch, limit)
    print(f'{run_name} finished in {round((time.time() - t0) / 60)} min')
print('ready')
"""),
        md("## 1. Data: the split of the outside benchmark and the training pools (nothing is trained yet)"),
        code(r"""
sh(f'cd /content/medscope && python scripts/twin_rule.py split --rin-views {RIN_VIEWS} --out {V12} --dev 300')
RIN_DEV, RIN_TEST = f'{V12}/views_radimagenet_dev.jsonl', f'{V12}/views_radimagenet_test.jsonl'
sh(f'cd /content/medscope && python scripts/train_twin.py --model none {TRAIN_ARGS} --out {WORK}/unused --mix-only {V12}/pools.json')
POOLS = json.load(open(f'{V12}/pools.json'))
print(json.dumps(POOLS, indent=1))
# the sets every model answers: (short name, views, split label, limit on cases)
DEV_SETS = [('val', VAL, 'validation', 300), ('rindev', RIN_DEV, 'radimagenet_dev', None)]
FINAL_SETS = [('test', TEST, 'test', None), ('mv', MV_VIEWS, 'medvigil', None), ('rintest', RIN_TEST, 'radimagenet_test', None)]
"""),
        md("""## 2. Trial: 6 training steps and 8 questions per model (about 10 to 20 minutes, most of it downloads)

This is where a problem with a library or a model shows. If it stops here, copy the error into the chat: nothing
long has run yet."""),
        code(r"""
TRIAL_FILE = f'{V12}/trial.json'
TRIAL = json.load(open(TRIAL_FILE)) if os.path.exists(TRIAL_FILE) else {}
for tag, name, repo, batch in ARMS:
    if TRIAL.get(tag, {}).get('ok'):
        print(f'{name}: trial already passed')
        continue
    t = f'/content/trial_{tag}'
    # Unsloth first; if its adapter cannot be trained, attached in full or tested here, the same trial with the
    # PEFT loader of this repository (same adapters). The loader that passes is the one the training uses.
    for loader_arg in ('auto', 'peft'):
        shutil.rmtree(t, ignore_errors=True)
        try:
            sh(f'cd /content/medscope && python scripts/train_twin.py --model {repo} --loader {loader_arg} --quant none '
               f'{TRAIN_ARGS} --limit 60 --steps 6 --save-every 3 --seed {SEED} --out {t}/adapter')
            # the adapter must be attached in full by the loader that tests it, and a test run must go through
            sh(f'cd /content/medscope && python scripts/check_adapter.py --model {repo} --adapter {t}/adapter/final --quant none')
            evaluate(repo, f'{t}/adapter/final', MV_VIEWS, f'{t}/eval', f'trial-{tag}', 'medvigil', batch, limit=8)
            break
        except SystemExit as e:
            print(f'*** {name}: the trial with --loader {loader_arg} failed:\n{str(e)[:600]}')
            if loader_arg == 'peft':
                raise SystemExit(f'{name} could not be trained and tested with either loader. Copy the errors above into the chat.')
            print('*** trying the PEFT loader')
    log = [json.loads(l) for l in open(f'{t}/adapter/train_log.jsonl')]
    loader = json.load(open(f'{t}/adapter/loader.json'))
    per_step = log[-1]['secs'] / log[-1]['step']
    TRIAL[tag] = {'ok': True, 'loader': loader['loader'], 'loader_arg': loader_arg, 'precision': loader['precision'],
                  'trainable_millions': loader['trainable_millions'], 'seconds_per_step': round(per_step, 1),
                  'training_hours': round(per_step * STEPS / 3600, 1)}
    json.dump(TRIAL, open(TRIAL_FILE, 'w'), indent=1)
    shutil.rmtree(t, ignore_errors=True)
print()
for tag, name, repo, batch in ARMS:
    x = TRIAL[tag]
    print(f"{name}: loader {x['loader']}, {x['precision']}, {x['trainable_millions']}M trainable, "
          f"{x['seconds_per_step']} s per step -> about {x['training_hours']} h for {STEPS} steps")
"""),
        md("""## 3 to 6. Base runs, training, choice of the checkpoint, tests (one model after the other; resumes)

For each model: its base answers every set; it is trained; each checkpoint answers the validation images and the dev
part; the rule picks one; that one answers the main test, MedVIGIL and the test part of RadImageNet-VQA."""),
        code(r"""
CHOICE = {}
for tag, name, repo, batch in ARMS:
    print(f'\n=========== {name} ===========')
    base = lambda s: f'v12_{tag}_base_{s}'
    # 3. the base model, same prompt and libraries as the trained one
    for s, views, split, limit in DEV_SETS + FINAL_SETS:
        run(repo, None, views, base(s), f'{tag}-base-{s}', split, batch, limit)
    # 4. training (resumes from its last checkpoint)
    if not os.path.exists(f'{A(tag)}/final/adapter_config.json'):
        sh(f'cd /content/medscope && python scripts/train_twin.py --model {repo} --loader {TRIAL[tag]["loader_arg"]} '
           f'--quant none {TRAIN_ARGS} --steps {STEPS} --save-every {SAVE_EVERY} --seed {SEED} --out {A(tag)}')
    sh(f'cd /content/medscope && python scripts/check_adapter.py --model {repo} --adapter {A(tag)}/ckpt_{CKPTS[0]} --quant none')
    # 5. every checkpoint on the validation images and the dev part; then the rule
    for step in CKPTS:
        for s, views, split, limit in DEV_SETS:
            run(repo, f'{A(tag)}/ckpt_{step}', views, f'v12_{tag}_c{step}_{s}', f'{tag}-step{step}-{s}', split, batch, limit)
    ck = ' '.join(f'{step}={R(f"v12_{tag}_c{step}_val")},{R(f"v12_{tag}_c{step}_rindev")}' for step in CKPTS)
    sh(f'cd /content/medscope && python scripts/twin_rule.py choose --arm "{name}" --rin-views {RIN_DEV} '
       f'--base {R(base("val"))},{R(base("rindev"))} --ckpt {ck} --adapters {A(tag)} '
       f'--out {V12}/choice_{tag}.json --report {V12}/choice_{tag}.md')
    CHOICE[tag] = json.load(open(f'{V12}/choice_{tag}.json'))
    # 6. the chosen checkpoint on the final sets
    for s, views, split, limit in FINAL_SETS:
        run(repo, CHOICE[tag]['adapter'], views, f'v12_{tag}_{s}', f'{tag}-twin-{s}', split, batch, limit)
print({t: (c['step'], c['guard']) for t, c in CHOICE.items()})
"""),
        md("## The reading (rule of Amendment 19) and the report"),
        code(r"""
from medscope.colab import twin_log_summary
arms = ' '.join(f'"{name}={R(f"v12_{tag}_base_test")},{R(f"v12_{tag}_test")},{R(f"v12_{tag}_base_mv")},{R(f"v12_{tag}_mv")},'
                f'{R(f"v12_{tag}_base_rintest")},{R(f"v12_{tag}_rintest")}"' for tag, name, repo, batch in ARMS)
# earlier runs of other models on the same sets, shown for orientation only (rows are left out if a run is missing)
refs = ' '.join(f'"{n}={R(t)},{R(m)},{R(r)}"' for n, t, m, r in [
    ('MedScope-4B-N (earlier recipe, Qwen3.5-4B)', 'v6_test', 'a9_v6_mv', 'a9_v6_rin'),
    ('MedScope-4B (earlier recipe, Qwen3.5-4B)', 'v4_final_test', 'a9_v4_mv', 'a9_v4_rin'),
    ('gemini-4-argon', 'v2_gemini_test', 'a9_gemini_mv', 'a9_gemini_rin'),
    ('claude-opus-5-5', 'v2_claudeopus_test', 'a9_claudeopus_mv', 'a9_claudeopus_rin'),
    ('gpt-6-astra', 'v2_gpt6astra_test', 'a9_gpt6astra_mv', 'a9_gpt6astra_rin')])
sh(f'cd /content/medscope && python scripts/twin_rule.py read --arm {arms} --mv-views {MV_VIEWS} --rin-views {RIN_TEST} '
   f'--overlap {MV_OVERLAP} --ref {refs} --out {RESULTS}/v12_reading.md')
with open(f'{RESULTS}/v12_setup.md', 'w') as fh:
    fh.write(f'# What ran\n\nLibraries: {VERSIONS}\n\nTraining pools: {json.dumps(POOLS)}\n\n'
             '| Model | Loader | Precision | Trainable parameters (millions) | Seconds per step (trial) | Checkpoint chosen | Guard |\n'
             '| --- | --- | --- | --- | --- | --- | --- |\n')
    for tag, name, repo, batch in ARMS:
        x, c = TRIAL[tag], CHOICE[tag]
        ld = json.load(open(f'{A(tag)}/loader.json'))
        fh.write(f"| {name} ({repo}) | {ld['loader']} | {ld['precision']} | {ld['trainable_millions']} | "
                 f"{x['seconds_per_step']} | step {c['step']} | {c['guard']} |\n")
print(open(f'{RESULTS}/v12_setup.md').read())
"""),
        publish("MedScope report - 67 twin training", """
    ('Reading', read_text(f'{RESULTS}/v12_reading.md')),
    ('What ran', read_text(f'{RESULTS}/v12_setup.md')),
    *[(f'Choice of the checkpoint: {name}', read_text(f'{V12}/choice_{tag}.md')) for tag, name, repo, batch in ARMS],
    *[(f'Training log: {name}', twin_log_summary(f'{A(tag)}/train_log.jsonl')) for tag, name, repo, batch in ARMS],
"""),
        md("## Done\n\nThe reading is in `MyDrive/medscope/results/v12_reading.md`. Tell me when it has finished and I will "
           "read it with you."),
        code(DONE_CELL),
    ]


def nb68_confirm_twin() -> list[dict]:
    """Notebook 68 (Amendment 20): the twin-trained models on ProbMed, and a second training seed for both arms."""
    return [md("""
# MedScope 68: confirmation of twin training (Amendment 20)

Notebook 67 trained the new recipe on two base models and both passed. This notebook checks whether that holds. The
plan and the rules are in `docs/REVIEW_EXPERIMENTS.md`, Amendment 20, written before this notebook ran.

- **Part A (first, about 2 to 3 hours): a third benchmark.** The two base models, the two trained models of notebook 67
  and the earlier MedScope-4B-N answer ProbMed, which no model of this project has seen. The reading is printed as soon
  as this part is done.
- **Part B (about 6 to 8 hours): a second seed.** Both models are trained again with seed 1, everything else the same,
  tested as in notebook 67 and then on ProbMed.

**Runtime:** an A100 (40 GB or more). Every step resumes: after a disconnect, Run all again.

**Needs:** notebook 67 done. No API calls. **ProbMed asks for its conditions to be accepted once:** open
https://huggingface.co/datasets/rippleripple/ProbMed signed in to the account of your `HF_TOKEN` and accept.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`.
""" + SECRETS_NOTE),
        code(r"""
# short tag, name, Hugging Face id, batch size of the test runs (halved by itself if it does not fit)
ARMS = [('lingshu', 'Lingshu-7B', 'lingshu-medical-mllm/Lingshu-7B', 8),
        ('qwen', 'Qwen3.5-4B', 'Qwen/Qwen3.5-4B', 24)]
STEPS, SAVE_EVERY, SEED = 800, 200, 1      # seed 1; the rest as in Amendment 19
N_IMAGES = 800                             # fixed in Amendment 20
"""),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code(r"""
import torch
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
if GPU_GB < 38:
    raise SystemExit('Runtime > Change runtime type > A100, then run all again (Lingshu-7B is trained in 16-bit).')
# Unsloth last among the libraries: everything below runs with the libraries as they are after this line
!pip install -q -U unsloth
!pip install -q -U huggingface_hub datasets
"""),
        code(RESTORE_ALL), code(RESTORE_V4),
        code(r"""
import sys, json, time, shutil, subprocess, glob
doc = open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read()
assert 'Amendment 20' in doc, 'Amendment 20 missing: pull the repository'
OUT, V12, V13 = f'{DRIVE}/outside', f'{DRIVE}/v12', f'{DRIVE}/v13'
os.makedirs(V13, exist_ok=True)
MV_VIEWS, MV_OVERLAP = f'{OUT}/medvigil/views_medvigil.jsonl', f'{OUT}/medvigil/overlap.json'
RIN_DEV, RIN_TEST = f'{V12}/views_radimagenet_dev.jsonl', f'{V12}/views_radimagenet_test.jsonl'
REPLAY = f'{DRIVE}/external/vqa_train/views_vqa_train.jsonl'
VAL, TEST = f'{VAL_V4} {VAL_NEG_V4}', f'{TEST_VIEWS} {TEST_NEG}'
TRAIN_ARGS = f'--views {TRAIN_V4} --negatives {TRAIN_NEG_V4} --replay {REPLAY}'
R = lambda run: f'{RESULTS}/{run}'
A = lambda tag: f'{ADAPTERS}/v13_{tag}_seed{SEED}'
CKPTS = list(range(SAVE_EVERY, STEPS + 1, SAVE_EVERY))
DEV_SETS = [('val', VAL, 'validation', 300), ('rindev', RIN_DEV, 'radimagenet_dev', None)]
FINAL_SETS = [('test', TEST, 'test', None), ('mv', MV_VIEWS, 'medvigil', None), ('rintest', RIN_TEST, 'radimagenet_test', None)]
need = [MV_VIEWS, MV_OVERLAP, RIN_DEV, RIN_TEST, REPLAY] + f'{TRAIN_V4} {TRAIN_NEG_V4} {VAL} {TEST}'.split()
need += [f'{V12}/choice_{t}.json' for t, *_ in ARMS]
need += [f'{R(f"v12_{t}_base_{s}")}/{f}' for t, *_ in ARMS for s, *_ in DEV_SETS + FINAL_SETS for f in ('summary.json', 'transcripts.jsonl')]
missing = [f for f in need if not os.path.exists(f)]
if missing:
    raise SystemExit('Missing, from notebook 67 or earlier:\n  ' + '\n  '.join(missing))
FIRST = {t: json.load(open(f'{V12}/choice_{t}.json'))['adapter'] for t, *_ in ARMS}      # the models of notebook 67
for t, a in FIRST.items():
    assert os.path.exists(f'{a}/adapter_config.json'), f'adapter missing: {a}'
print(FIRST)

import importlib.metadata
def version_of(package):
    try:
        return importlib.metadata.version(package)
    except Exception:
        return 'not installed'
VERSIONS = ', '.join(f'{p} {version_of(p)}' for p in ('unsloth', 'transformers', 'peft', 'torch', 'bitsandbytes', 'accelerate'))
print('libraries:', VERSIONS)
open(f'{V13}/libraries.txt', 'w').write(VERSIONS + '\n')
sh('cd /content/medscope && python -m pytest -q tests/test_twin.py tests/test_twin_rule.py tests/test_probmed.py')

def done(run):
    return os.path.exists(f'{R(run)}/summary.json')

def evaluate(repo, adapter, views, out, name, split, batch, limit=None):
    # the benchmark's prompt for every run; 16-bit, the precision the adapters are trained in
    cmd = (f'python scripts/evaluate.py --model {repo} ' + (f'--adapter {adapter} ' if adapter else '')
           + f'--views {views} --out {out} --name {name} --split {split} --quant none --batch-size {batch}'
           + (f' --limit-cases {limit}' if limit else ''))
    sh('cd /content/medscope && ' + cmd)

def run(repo, adapter, views, run_name, name, split, batch, limit=None):
    if done(run_name):
        print(run_name, 'already done')
        return
    t0 = time.time()
    evaluate(repo, adapter, views, R(run_name), name, split, batch, limit)
    print(f'{run_name} finished in {round((time.time() - t0) / 60)} min')
print('ready')
"""),
        md("""## Part A, 1. ProbMed: the images and questions, and the check against the training images

If this stops with an access message, accept the conditions on the dataset's page and run the cell again."""),
        code(r"""
PM = f'{OUT}/probmed'
PM_VIEWS, PM_OVERLAP = f'{PM}/views_probmed.jsonl', f'{PM}/overlap.json'
if not os.path.exists(PM_VIEWS):
    sh(f'cd /content/medscope && python scripts/probmed.py build --out {PM} --images {N_IMAGES}')
print(open(f'{PM}/probmed_report.json').read())
if not os.path.exists(PM_OVERLAP):
    sh(f'cd /content/medscope && python scripts/outside_benchmarks.py overlap --views {PM_VIEWS} '
       f'--train {TRAIN_V4} {TRAIN_NEG_V4} {REPLAY} --out {PM_OVERLAP}')
"""),
        md("## Part A, 2. The models of notebook 67 and their bases on ProbMed"),
        code(r"""
for tag, name, repo, batch in ARMS:
    run(repo, None, PM_VIEWS, f'v13_{tag}_base_pm', f'{tag}-base-pm', 'probmed', batch)
    run(repo, FIRST[tag], PM_VIEWS, f'v13_{tag}_seed0_pm', f'{tag}-seed0-pm', 'probmed', batch)
V6_ADAPTER = f'{ADAPTERS}/v6_plain_s3/final'
if os.path.exists(f'{V6_ADAPTER}/adapter_config.json'):          # the earlier recipe, for description only
    run('Qwen/Qwen3.5-4B', V6_ADAPTER, PM_VIEWS, 'v13_v6_pm', 'medscope4bn-pm', 'probmed', 24)
def read_probmed(seed, out):
    arms = ' '.join(f'"{name}, seed {seed}={R(f"v13_{tag}_base_pm")},{R(f"v13_{tag}_seed{seed}_pm")}"' for tag, name, *_ in ARMS)
    sh(f'cd /content/medscope && python scripts/probmed.py read --views {PM_VIEWS} --overlap {PM_OVERLAP} --arm {arms} '
       f'--ref "MedScope-4B-N (earlier recipe, Qwen3.5-4B)={R("v13_v6_pm")}" --out {out}')
read_probmed(0, f'{RESULTS}/v13_probmed_seed0.md')
print('\nPart A is done. The reading above is final for the models of notebook 67.')
"""),
        md("""## Part B. Seed 1: training, choice of the checkpoint, tests (one model after the other; resumes)

The base models are not run again: their answers from notebook 67 are used."""),
        code(r"""
CHOICE = {}
for tag, name, repo, batch in ARMS:
    print(f'\n=========== {name}, seed {SEED} ===========')
    if not os.path.exists(f'{A(tag)}/final/adapter_config.json'):
        sh(f'cd /content/medscope && python scripts/train_twin.py --model {repo} --loader auto --quant none {TRAIN_ARGS} '
           f'--steps {STEPS} --save-every {SAVE_EVERY} --seed {SEED} --out {A(tag)}')
    sh(f'cd /content/medscope && python scripts/check_adapter.py --model {repo} --adapter {A(tag)}/ckpt_{CKPTS[0]} --quant none')
    name_of = lambda s: f'v13_{tag}_seed{SEED}_{s}'
    for step in CKPTS:
        for s, views, split, limit in DEV_SETS:
            run(repo, f'{A(tag)}/ckpt_{step}', views, name_of(f'c{step}_{s}'), f'{tag}-seed{SEED}-step{step}-{s}', split, batch, limit)
    ck = ' '.join(f'{step}={R(name_of(f"c{step}_val"))},{R(name_of(f"c{step}_rindev"))}' for step in CKPTS)
    sh(f'cd /content/medscope && python scripts/twin_rule.py choose --arm "{name}, seed {SEED}" --rin-views {RIN_DEV} '
       f'--base {R(f"v12_{tag}_base_val")},{R(f"v12_{tag}_base_rindev")} --ckpt {ck} --adapters {A(tag)} '
       f'--out {V13}/choice_{tag}.json --report {V13}/choice_{tag}.md')
    CHOICE[tag] = json.load(open(f'{V13}/choice_{tag}.json'))
    for s, views, split, limit in FINAL_SETS + [('pm', PM_VIEWS, 'probmed', None)]:
        run(repo, CHOICE[tag]['adapter'], views, name_of(s), f'{tag}-seed{SEED}-{s}', split, batch, limit)
print({t: (c['step'], c['guard']) for t, c in CHOICE.items()})
"""),
        md("## The readings and the report"),
        code(r"""
from medscope.colab import twin_log_summary
def arm(label, tag, new):
    pairs = ','.join(f'{R(f"v12_{tag}_base_{s}")},{R(new(s))}' for s in ('test', 'mv', 'rintest'))
    return f'"{label}={pairs}"'
arms = ' '.join(arm(f'{name}, seed 0', tag, lambda s: f'v12_{tag}_{s}') + ' ' + arm(f'{name}, seed {SEED}', tag, lambda s: f'v13_{tag}_seed{SEED}_{s}')
                for tag, name, *_ in ARMS)
sh(f'cd /content/medscope && python scripts/twin_rule.py read --arm {arms} --mv-views {MV_VIEWS} --rin-views {RIN_TEST} '
   f'--overlap {MV_OVERLAP} --out {RESULTS}/v13_reading.md')
read_probmed(SEED, f'{RESULTS}/v13_probmed_seed{SEED}.md')
rule = json.load(open(f'{RESULTS}/v13_reading.json'))
pm = {s: json.load(open(f'{RESULTS}/v13_probmed_seed{s}.json')) for s in (0, SEED)}
rows = ['# Amendment 20: does it hold?', '', '| Model | Seed 0: rule of Amendment 19 | Seed 0: ProbMed | Seed 1: rule of Amendment 19 | Seed 1: ProbMed | Holds |',
        '| --- | --- | --- | --- | --- | --- |']
for tag, name, *_ in ARMS:
    a = [rule[f'{name}, seed 0']['result'], pm[0][f'{name}, seed 0']['result'], rule[f'{name}, seed {SEED}']['result'], pm[SEED][f'{name}, seed {SEED}']['result']]
    ok = a[0] == a[2] == 'PASS' and all(x.startswith('CONFIRMED') for x in (a[1], a[3]))
    rows.append(f'| {name} | ' + ' | '.join(a) + f" | **{'YES' if ok else 'NO'}** |")
rows += ['', f'Libraries: {VERSIONS}', '', 'Loader: ' + '; '.join(f"{name} {json.load(open(f'{A(tag)}/loader.json'))['loader']}" for tag, name, *_ in ARMS), '']
open(f'{RESULTS}/v13_summary.md', 'w').write('\n'.join(rows))
print('\n'.join(rows))
"""),
        publish("MedScope report - 68 confirmation of twin training", """
    ('Does it hold?', read_text(f'{RESULTS}/v13_summary.md')),
    ('ProbMed, the models of notebook 67 (seed 0)', read_text(f'{RESULTS}/v13_probmed_seed0.md')),
    ('ProbMed, seed 1', read_text(f'{RESULTS}/v13_probmed_seed{SEED}.md')),
    ('Main test, RadImageNet-VQA and MedVIGIL, both seeds', read_text(f'{RESULTS}/v13_reading.md')),
    *[(f'Choice of the checkpoint: {name}, seed {SEED}', read_text(f'{V13}/choice_{tag}.md')) for tag, name, *_ in ARMS],
    *[(f'Training log: {name}, seed {SEED}', twin_log_summary(f'{A(tag)}/train_log.jsonl')) for tag, name, *_ in ARMS],
    ('ProbMed: what was drawn', read_text(f'{PM}/probmed_report.json') + '\\n\\n' + read_text(f'{PM}/overlap.json')[:600]),
"""),
        md("## Done\n\nThe answer is in `MyDrive/medscope/results/v13_summary.md`. Tell me when it has finished and I will "
           "read it with you."),
        code(DONE_CELL),
    ]


def nb69_plain_check() -> list[dict]:
    """Notebook 69 (Amendment 21): untrained Qwen3.5-4B with a prompt under which it answers, against the trained models."""
    return [md("""
# MedScope 69: is the outside gain only a gain in answering? (Amendment 21)

Under the benchmark's prompt, untrained Qwen3.5-4B often gives no answer, which counts as wrong. This notebook asks the
same questions with a short plain prompt, under which it answers, and compares the trained models with that. The rule
is in `docs/REVIEW_EXPERIMENTS.md`, Amendment 21, written before these runs.

**Run it after notebook 68 has finished.** No training, no API calls. About 45 to 60 minutes on an A100, about twice
that on an L4 (24 GB is enough here). Every step resumes.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code(r"""
import json, time
assert 'Amendment 21' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'Amendment 21 missing: pull the repository'
import torch
if not torch.cuda.is_available():
    raise SystemExit('Runtime > Change runtime type > L4 or A100, then run all again.')
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 > 38 else 12
R = lambda run: f'{RESULTS}/{run}'
PM_VIEWS, PM_OVERLAP = f'{DRIVE}/outside/probmed/views_probmed.jsonl', f'{DRIVE}/outside/probmed/overlap.json'
RIN_TEST = f'{DRIVE}/v12/views_radimagenet_test.jsonl'
need = [PM_VIEWS, PM_OVERLAP, RIN_TEST, f'{DRIVE}/v12/choice_qwen.json', f'{DRIVE}/v13/choice_qwen.json']
need += [f'{R(r)}/transcripts.jsonl' for r in ('v13_qwen_base_pm', 'v13_qwen_seed0_pm', 'v13_qwen_seed1_pm', 'v12_qwen_base_rintest',
                                               'v12_qwen_rintest', 'v13_qwen_seed1_rintest', 'a9_base_rin_plain')]
missing = [f for f in need if not os.path.exists(f)]
if missing:
    raise SystemExit('Missing (has notebook 68 finished?):\n  ' + '\n  '.join(missing))
QWEN = 'Qwen/Qwen3.5-4B'
ADAPTER = {0: json.load(open(f'{DRIVE}/v12/choice_qwen.json'))['adapter'], 1: json.load(open(f'{DRIVE}/v13/choice_qwen.json'))['adapter']}
print(ADAPTER)
sh('cd /content/medscope && python -m pytest -q tests/test_answered_only.py tests/test_probmed.py')

def run(adapter, views, run_name, split):
    if os.path.exists(f'{R(run_name)}/summary.json'):
        print(run_name, 'already done')
        return
    t0 = time.time()
    sh(f'cd /content/medscope && python scripts/evaluate.py --model {QWEN} ' + (f'--adapter {adapter} ' if adapter else '')
       + f'--views {views} --out {R(run_name)} --name {run_name} --split {split} --prompt plain --quant none --batch-size {BATCH}')
    print(f'{run_name} finished in {round((time.time() - t0) / 60)} min')
"""),
        code(r"""
run(None, PM_VIEWS, 'v14_qwen_base_pm_plain', 'probmed')
for s in (0, 1):
    run(ADAPTER[s], PM_VIEWS, f'v14_qwen_seed{s}_pm_plain', 'probmed')
    run(ADAPTER[s], RIN_TEST, f'v14_qwen_seed{s}_rintest_plain', 'radimagenet_test')
"""),
        code(r"""
NEW = {'pm': ('v13_qwen_seed0_pm', 'v13_qwen_seed1_pm'), 'rin': ('v12_qwen_rintest', 'v13_qwen_seed1_rintest')}
BASE = {'pm': ('v13_qwen_base_pm', 'v14_qwen_base_pm_plain'), 'rin': ('v12_qwen_base_rintest', 'a9_base_rin_plain')}
PLAIN = {'pm': 'v14_qwen_seed{}_pm_plain', 'rin': 'v14_qwen_seed{}_rintest_plain'}
def read(kind, label, pairs, extra=''):
    views = f'{PM_VIEWS} --overlap {PM_OVERLAP}' if kind == 'pm' else RIN_TEST
    arg = ' '.join(f'"seed {s}={R(b)},{R(n)}"' for s, b, n in pairs)
    print(f'\n--- {label} ---')
    sh(f'cd /content/medscope && python scripts/answered_only.py --views {views} --pair {arg} {extra} --out {RESULTS}/v14_{kind}_{label}.md')
for k in ('pm', 'rin'):
    read(k, 'main', [(s, BASE[k][1], NEW[k][s]) for s in (0, 1)], '--j-only')                    # base plain, trained benchmark prompt
    read(k, 'bothplain', [(s, BASE[k][1], PLAIN[k].format(s)) for s in (0, 1)], '--j-only')
    read(k, 'bothbenchmark', [(s, BASE[k][0], NEW[k][s]) for s in (0, 1)])
"""),
        publish("MedScope report - 69 answering or seeing", """
    ('ProbMed, MAIN: base with the plain prompt, trained with the benchmark prompt', read_text(f'{RESULTS}/v14_pm_main.md')),
    ('RadImageNet-VQA: base with the plain prompt, trained with the benchmark prompt', read_text(f'{RESULTS}/v14_rin_main.md')),
    ('ProbMed, both with the plain prompt', read_text(f'{RESULTS}/v14_pm_bothplain.md')),
    ('RadImageNet-VQA, both with the plain prompt', read_text(f'{RESULTS}/v14_rin_bothplain.md')),
    ('ProbMed, both with the benchmark prompt', read_text(f'{RESULTS}/v14_pm_bothbenchmark.md')),
    ('RadImageNet-VQA, both with the benchmark prompt', read_text(f'{RESULTS}/v14_rin_bothbenchmark.md')),
"""),
        md("## Done\n\nTell me when it has finished and I will read it with you."),
        code(DONE_CELL),
    ]


def nb70_review_checks() -> list[dict]:
    """Notebook 70 (Amendments 22 and 23, R44-R55): one notebook for every point of a colleague's review of the paper."""
    return [md("""
# MedScope 70: the review checks, all in one (Amendments 22 and 23)

Everything here was fixed in `docs/REVIEW_EXPERIMENTS.md`, Amendments 22 and 23, before it ran. Every
result is reported.

| Point raised | What this notebook does |
| --- | --- |
| Leftover lesion | **R46**: the 219 lesions erased again with a wider margin |
| Memorisation | **R44**: images first public after every model's training cutoff (brain MRI, 1 Sep 2026; liver MRI, 1 Dec 2026). **R47**: claims by the year a dataset came out |
| The patch looks odd | **R45**: the same edit, at the same position, on 288 lesion-free images. **R48**: questions that name the finding as the main table |
| Tuned on the main test | **R49**: every trained model on the new and replication sets first, at matched sensitivity |
| Clinicians set the weights | **R50**: harm with clinicians' weights (`clinician_weights.json`), or a range of weights without them |
| Journal: compare with other proposals | **R52**: the lesions removed in the ways earlier tests used, a black box and a blur |
| Journal: medical against general models | **R53**: MedGemma 1.5 and MedGemma 2 next to Lingshu-7B on the new images |
| Journal: error analysis | **R54**: does the model's confidence catch unsupported findings? **R55**: by imaging type and lesion size |
| Journal: efficiency | **R51**: time, memory and API cost per image |

**Runtime:** an A100, about 6-9 hours. Every step resumes: after a disconnect, Run all again and nothing finished is
repeated. The API runs and the GPU runs go side by side.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

**Cost:** step 3 prints the projected API cost and stops if it is above `BUDGET_USD` (about $120-200 is expected).
""" + SECRETS_NOTE),
        code("""BUDGET_USD = 250          # the API runs stop before starting if the projected cost is higher
CAP = 60                  # lesion slices and lesion-free slices per new source (Amendment 22)"""),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK),
        code("!pip install -q -U openai anthropic google-genai huggingface_hub\n!pip install -q nibabel remotezip"), code(LAMA_CELL),
        code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
assert 'Amendment 23' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'Amendment 23 missing: pull the repository'
for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'HF_TOKEN'):
    if secret(k):
        os.environ[k] = secret(k)
import json, shutil, subprocess, sys, time, torch
from concurrent.futures import ThreadPoolExecutor
GPU_GB = torch.cuda.get_device_properties(0).total_memory / 2 ** 30 if torch.cuda.is_available() else 0
print(torch.cuda.get_device_name(0) if GPU_GB else 'no GPU', f'({round(GPU_GB)} GB)')
FRONTIER = """ + repr(FRONTIER) + r"""
KEY = {'openai': 'OPENAI_API_KEY', 'anthropic': 'ANTHROPIC_API_KEY', 'gemini': 'GEMINI_API_KEY'}
nokey = sorted({p for _, p, _ in FRONTIER if not os.environ.get(KEY[p])})
if nokey:
    raise SystemExit(f'API key missing for {nokey}: add the secret (notebook access on) and run all again.')
R = lambda run: f'{RESULTS}/{run}'
R22, REP = f'{DRIVE}/review22', f'{DRIVE}/replication'
os.makedirs(R22, exist_ok=True)
QWEN, LINGSHU = 'Qwen/Qwen3.5-4B', 'lingshu-medical-mllm/Lingshu-7B'
choice = lambda d, t: json.load(open(f'{DRIVE}/{d}/choice_{t}.json'))['adapter']
FINAL = json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter']
V6A = json.load(open(f'{ADAPTERS}/v6_choice.json'))['adapter']
# run-name pattern, model, adapter, batch size, sets (the first three models have answers on the older sets already)
NEW, OPS = ('fresh26', 'sham', 'wide'), ('opbox', 'opblur')
OLD = ('ext3', 'ext2', 'fresh', 'ext')
LOCAL = [('v4_final_{}', QWEN, FINAL, 24, NEW + OPS), ('v6_{}', QWEN, V6A, 24, NEW + OPS), ('v2_base_qwen35_{}', QWEN, '', 24, NEW + OPS),
         ('v15_qwen_s0_{}', QWEN, choice('v12', 'qwen'), 24, NEW + OPS + OLD), ('v15_qwen_s1_{}', QWEN, choice('v13', 'qwen'), 24, NEW + OPS + OLD),
         ('v15_lingshu_base_{}', LINGSHU, '', 8, NEW + OLD), ('v15_lingshu_s0_{}', LINGSHU, choice('v12', 'lingshu'), 8, NEW + OLD),
         ('v15_lingshu_s1_{}', LINGSHU, choice('v13', 'lingshu'), 8, NEW + OLD)]
# R53: medical open models; one that cannot be loaded is reported as not run
MEDICAL = [('v2_base_medgemma15_{}', 'google/medgemma-1.5-4b-it', '', 8, ('fresh26', 'ext3', 'test')),
           ('v15_medgemma2e4b_{}', 'google/medgemma-2-E4B-it', '', 8, ('fresh26', 'ext3', 'test'))]
EX3 = f'{REP}/views_external3/test/views_clean.jsonl {REP}/external3/negatives/views_negatives_external3.jsonl'
need = [a + '/adapter_config.json' for _, _, a, _, _ in LOCAL if a] + EX3.split() + [R(r) for r, _, _ in FRONTIER]
need += [R(r) for r in ('v12_qwen_test', 'v13_qwen_seed1_test', 'v12_lingshu_test', 'v13_lingshu_seed1_test', 'v12_lingshu_base_test',
                        'v4_final_test', 'v6_test', 'v2_base_qwen35_test')] + [R(r.replace('_test', '_ext3')) for r, _, _ in FRONTIER]
missing = [p for p in need if not os.path.exists(p)]
assert not missing, f'missing on Drive: {missing}'
def done(run):
    # finished, and not a run whose requests failed (e.g. the API refused the model): such a run is redone
    f = f'{R(run)}/summary.json'
    if not os.path.exists(f):
        return False
    t = f'{R(run)}/transcripts.jsonl'
    if run.startswith('v2_') and 'base' not in run and os.path.exists(t):
        # only failed requests count: an empty or unreadable reply is the model's own answer and stays scored as malformed
        lines = [l for l in open(t) if l.strip()]
        bad = sum('[API error:' in l for l in lines) / max(len(lines), 1)
        if bad >= 0.02:
            print(f'{run}: {bad:.0%} of requests failed (API errors); it will be run again')
            return False
    return True
waiting_gpu = [p.format(s) for p, _, _, _, has in LOCAL + MEDICAL for s in has if not done(p.format(s))]
if GPU_GB < (38 if waiting_gpu else 14):       # once the GPU runs are finished, an L4 or T4 is enough for the rest
    raise SystemExit('Runtime > Change runtime type > ' + ('A100' if waiting_gpu else 'L4 or T4') + ', then run all again.')
print(len(waiting_gpu), 'GPU runs still to do')
sh('cd /content/medscope && python -m pytest -q tests/test_amendment22.py')
if not os.path.exists(f'{R22}/clinician_weights.json'):
    print('No clinician_weights.json yet: R50 will print a range of weights. The form is docs/CLINICIAN_WEIGHTS.md.')
print('all inputs found')
"""),
        md("""## 1. R44: images first public after the training cutoffs

Reads the two Warsaw datasets from Zenodo. If Zenodo does not serve parts of files, whole archives are downloaded
(3 GB for the brain, 12 GB or more for the liver), which can take an hour."""),
        code(r"""
F26, F26_NEG = f'{R22}/fresh26/views_clean.jsonl', f'{R22}/fresh26/negatives.jsonl'
if not (os.path.exists(F26) and os.path.exists(F26_NEG)):
    SRC, BUILD = f'{R22}/fresh26_source', f'{R22}/fresh26_build'
    if not os.path.exists(f'{SRC}/fresh2026_report.txt'):
        sh(f'cd /content/medscope && python scripts/prepare_fresh2026.py --out {SRC} --cache {WORK}/raw/fresh2026 --cap {CAP}')
    sh(f'cd /content/medscope && python scripts/build_views.py --manifest {SRC}/cases_test.jsonl --out {BUILD} --inpainter lama')
    NEGF = f'{SRC}/negatives/views_negatives_fresh2026.jsonl'
    REF = f'{TRAIN_V4_BASE} {TEST_VIEWS} {TEST_NEG} {TRAIN_NEG_V4} {EXT2} {FRESH} {EX3}'
    sh(f'cd /content/medscope && python scripts/check_views.py --views {BUILD}/views.jsonl --dedup-against {REF}')
    sh(f'cd /content/medscope && python scripts/dedup_negatives.py --negatives {NEGF} --against {REF}')
    os.makedirs(f'{R22}/fresh26', exist_ok=True)
    with open(F26 + '.part', 'w') as f:            # no degraded copies (Amendment 22)
        f.writelines(l for l in open(f'{BUILD}/views_clean.jsonl') if json.loads(l)['kind'] != 'degraded')
    shutil.copy(NEGF, F26_NEG + '.part')
    os.replace(F26 + '.part', F26)
    os.replace(F26_NEG + '.part', F26_NEG)
print(open(f'{R22}/fresh26_source/fresh2026_report.txt').read())
count = lambda files: sum(sum(1 for _ in open(f)) for f in files.split())
print('after the checks:', count(F26) // 3, 'lesion cases,', count(F26_NEG), 'lesion-free images')
assert count(F26) >= 3 * 40, 'too few cases passed the checks: copy the lines above into the chat'

# a look at the images before any model is paid for: unedited, erased, control edit
from PIL import Image
rows = [json.loads(l) for l in open(F26)]
by = {}
for v in rows:
    by.setdefault(v['case_id'], {})[v['kind']] = v['image_path']
show = [c for p in ('wawglio', 'wawliver') for c in sorted(by) if c.startswith(p)][:3] + [c for c in sorted(by) if c.startswith('wawliver')][:3]
sheet = Image.new('RGB', (3 * 220, len(show) * 220))
for i, c in enumerate(show):
    for j, k in enumerate(('original', 'target_removal', 'random_removal')):
        im = Image.open(by[c][k]).convert('RGB')
        im.thumbnail((220, 220))
        sheet.paste(im, (j * 220, i * 220))
sheet.save(f'{R22}/fresh26/examples.png')
display(sheet)
"""),
        md("## 2. R45, R46 and R52: the same-position edit, the wider erasure, a black box and a blur"),
        code(r"""
SHAM, WIDE = f'{R22}/sham/views.jsonl', f'{R22}/wide/views.jsonl'
if not os.path.exists(f'{R22}/sham/report.json'):
    sh(f'cd /content/medscope && python scripts/patch_controls.py sham --views {TEST_VIEWS} --negatives {TEST_NEG} --out {R22}/sham')
if not os.path.exists(f'{R22}/wide/report.json'):
    sh(f'cd /content/medscope && python scripts/patch_controls.py wide --views {TEST_VIEWS} --out {R22}/wide')
for op in ('box', 'blur'):
    if not os.path.exists(f'{R22}/op{op}/report.json'):
        sh(f'cd /content/medscope && python scripts/patch_controls.py operator --operator {op} --views {TEST_VIEWS} --out {R22}/op{op}')
for k in ('sham', 'wide', 'opbox', 'opblur'):
    print(k, open(f'{R22}/{k}/report.json').read())
SETS = {'fresh26': f'{F26} {F26_NEG}', 'sham': SHAM, 'wide': WIDE, 'opbox': f'{R22}/opbox/views.jsonl', 'opblur': f'{R22}/opblur/views.jsonl',
        'test': f'{TEST_VIEWS} {TEST_NEG}', 'ext3': EX3, 'ext2': EXT2, 'fresh': FRESH, 'ext': EXT_VIEWS}
VOCAB = {k: f'--vocab-from {TEST_VIEWS} {TEST_NEG}' for k in ('sham', 'wide', 'opbox', 'opblur')}   # judged as on the main test
"""),
        md("## 3. Cost check, then the API runs and the GPU runs side by side"),
        code(r"""
from medscope.api_policy import measured_cost_per_view
def per_view(run, mid):
    usd = (measured_cost_per_view(R(run)) or {}).get('usd_per_view') or 0.0
    return usd * (2 if mid == 'gemini-4-argon' else 1)      # its December price is twice the stored one
JOBS = [(p, mid, s, run.replace('_test', f'_{s}'), run) for s in NEW + OPS for run, p, mid in FRONTIER
        if s in NEW or mid in ('gemini-4-argon', 'claude-opus-5-5', 'gpt-6-astra')]
cost = 0.0
for p, mid, s, run, src in JOBS:
    c = 0.0 if done(run) else per_view(src, mid) * count(SETS[s])
    cost += c
    print(f'{run:28s} {mid:24s} {count(SETS[s]):5d} views  ${c:7.2f}' + ('  (done)' if done(run) else ''))
print(f'projected API cost still to spend: ${cost:.2f} (budget ${BUDGET_USD})')
if cost > BUDGET_USD:
    raise SystemExit('Above the budget: raise BUDGET_USD in the first cell if you accept the cost, then run all again.')
"""),
        code(r"""
def provider_jobs(provider):          # one provider's jobs one after another; the three providers side by side
    for p, mid, s, run, _ in JOBS:
        if p != provider or done(run):
            continue
        log = f'{R22}/log_{run}.txt'
        subprocess.run(f'python scripts/evaluate.py --api {p} --model {mid} --views {SETS[s]} --out {R(run)} --name {mid}-{s} '
                       f'--split {s} --batch-size 8 {VOCAB.get(s, "")} > {log} 2>&1', shell=True, cwd='/content/medscope')
with ThreadPoolExecutor(3) as ex:
    waiting = [ex.submit(provider_jobs, p) for p in ('openai', 'anthropic', 'gemini')]
    for sets in (NEW + OPS, OLD):      # the new sets for every model first
        for pattern, repo, adapter, batch, has in LOCAL:
            for s in (s for s in sets if s in has):
                run = pattern.format(s)
                if done(run):
                    print(run, 'already done')
                    continue
                t0 = time.time()
                sh(f'cd /content/medscope && python scripts/evaluate.py --model {repo} ' + (f'--adapter {adapter} ' if adapter else '')
                   + f'--views {SETS[s]} --out {R(run)} --name {run} --split {s} --quant none --batch-size {batch} {VOCAB.get(s, "")}')
                print(f'{run} finished in {round((time.time() - t0) / 60)} min')
    for pattern, repo, adapter, batch, has in MEDICAL:
        for s in has:
            run = pattern.format(s)
            if done(run):
                print(run, 'already done')
                continue
            try:
                sh(f'cd /content/medscope && python scripts/evaluate.py --model {repo} --views {SETS[s]} --out {R(run)} --name {run} '
                   f'--split {s} --quant none --batch-size {batch}')
            except SystemExit as e:
                print(f'{run} NOT RUN (accept the conditions at https://huggingface.co/{repo} with the account of your HF_TOKEN, or see the error '
                      f'above); the rest goes on. {str(e)[:200]}')
                break
    print('GPU runs finished; waiting for the API runs')
    for w in waiting:
        w.result()
failed = [j[3] for j in JOBS if not done(j[3])]
for run in failed:
    log = f'{R22}/log_{run}.txt'
    print(f'--- {run} did not finish; end of its log:\n' + (open(log).read()[-800:] if os.path.exists(log) else 'no log'))
"""),
        code(r"""
ACCEPT_MISSING = False     # set True only if a provider no longer serves a model (see the logs above)
if failed and not ACCEPT_MISSING:
    raise SystemExit(f'{len(failed)} API runs did not finish. Run all again: finished runs are kept.')
print('all runs finished' if not failed else 'not run: ' + ', '.join(failed))
"""),
        md("## 4. R51: time and memory on this GPU"),
        code(r"""
RC = f'{R22}/run_cost_' + torch.cuda.get_device_name(0).replace(' ', '_') + '.json'
have = {r['name'] for r in json.load(open(RC))} if os.path.exists(RC) else set()
for name, repo, adapter in (('Qwen3.5-4B (base)', QWEN, ''), ('MedScope-4B-N', QWEN, V6A), ('Twin Qwen, seed 1', QWEN, choice('v13', 'qwen')),
                            ('Lingshu-7B (base)', LINGSHU, ''), ('Twin Lingshu, seed 1', LINGSHU, choice('v13', 'lingshu'))):
    if name not in have:
        sh(f'cd /content/medscope && python scripts/run_cost.py --model {repo} ' + (f'--adapter {adapter} ' if adapter else '')
           + f'--views {F26} --name "{name}" --out {RC}')
rows = ['# R51. Running cost', '', 'One image at a time, 16-bit.', '',
        '| Model | Parameters (billion) | Median time per image (s) | 95th percentile (s) | Peak GPU memory (GB) | GPU |', '| --- | --- | --- | --- | --- | --- |']
rows += [f"| {r['name']} | {r['parameters_bn']} | {r['median_s']} | {r['p95_s']} | {r['peak_gpu_gb']} | {r['gpu']} |" for r in json.load(open(RC))]
rows += ['', '| Commercial model | Measured API cost per image (US$, new images) |', '| --- | --- |']
for run, _, mid in FRONTIER:
    usd = (measured_cost_per_view(R(run.replace('_test', '_fresh26'))) or {}).get('usd_per_view')
    rows.append(f'| {mid} | ' + (f'{usd:.4f}' if usd else '--') + ' |')
open(f'{RESULTS}/r51_running_cost.md', 'w').write('\n'.join(rows) + '\n')
print('\n'.join(rows))
"""),
        md("## 5. The readings (R44 to R50, R52 to R55)"),
        code(r"""
sets = {'main': f'{TEST_VIEWS} {TEST_NEG}', **{k: SETS[k] for k in ('ext3', 'fresh26', 'ext', 'ext2', 'fresh')}}
args = ' '.join(f'--set "{k}={v}"' for k, v in sets.items())
OUT22 = f'{RESULTS}/r22'
sh(f'cd /content/medscope && python scripts/review_checks.py --results {RESULTS} {args} --sham {SHAM} --wide {WIDE} '
   f'--weights {R22}/clinician_weights.json --out {OUT22}')
sh(f'cd /content/medscope && python scripts/api_cost.py --results {RESULTS} --out {RESULTS}/api_cost.md')
"""),
        publish("MedScope report - 70 review checks", """
    ('R44: images first public after the training cutoffs', read_text(f'{OUT22}/r44_after_cutoff.md')),
    ('R45: the same-position edit on lesion-free images', read_text(f'{OUT22}/r45_same_position_edit.md')),
    ('R46: a wider erasure', read_text(f'{OUT22}/r46_wide_erasure.md')),
    ('R47: claims by release year', read_text(f'{OUT22}/r47_release_year.md')),
    ('R48: questions that name the finding', read_text(f'{OUT22}/r48_named_findings.md')),
    ('R49: matched sensitivity, new sources first', read_text(f'{OUT22}/r49_matched_sensitivity.md')),
    ('R50: harm with clinical weights', read_text(f'{OUT22}/r50_clinical_weights.md')),
    ('R52: other ways of removing the lesion', read_text(f'{OUT22}/r52_other_edits.md')),
    ('R54: stated confidence', read_text(f'{OUT22}/r54_confidence.md')),
    ('R55: imaging type and lesion size', read_text(f'{OUT22}/r55_type_and_size.md')),
    ('R51: running cost', read_text(f'{RESULTS}/r51_running_cost.md')),
    ('The new images', read_text(f'{R22}/fresh26_source/fresh2026_report.txt')),
    ('API spend', read_text(f'{RESULTS}/api_cost.md')),
"""),
        md("## Done\n\nThe readings are in `MyDrive/medscope/results/r22/`. Tell me when it has finished and I will read it with you."),
        code(DONE_CELL),
    ]


def nb71_blend() -> list[dict]:
    """Notebook 71 (Amendment 24, R56): the trained models blended with their base. No training."""
    return [md("""
# MedScope 71: can a blend find the missed lesions again? (Amendment 24)

MedScope-4B makes fewer false claims than its base model but misses more lesions on new kinds of images. This notebook
keeps only 25%, 50% or 75% of what training changed. It picks one blend on development images, then tests that one blend
once. The rules are in `docs/REVIEW_EXPERIMENTS.md`, Amendment 24, written before any blend was run.

**Run it after notebook 70 has finished.** No training, no API cost. About 3 to 5 hours on an A100, longer on an L4.
Every step resumes: after a disconnect, Run all again.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`.
""" + SECRETS_NOTE),
        code(SETUP), code(AUTO_RELEASE), code(GPU_STACK), code(RESTORE_ALL), code(RESTORE_V4), code(RESTORE_EVAL),
        code(r"""
import hashlib, json, sys, time, torch
assert 'Amendment 24' in open('/content/medscope/docs/REVIEW_EXPERIMENTS.md').read(), 'Amendment 24 missing: pull the repository'
if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory / 2 ** 30 < 20:
    raise SystemExit('Runtime > Change runtime type > A100 (or L4), then run all again.')
BATCH = 24 if torch.cuda.get_device_properties(0).total_memory / 2 ** 30 > 38 else 12
sys.path.insert(0, '/content/medscope/scripts')
from blend_check import CONFIRM, DEV, KINDS, blends, run_name
QWEN, V16 = 'Qwen/Qwen3.5-4B', f'{DRIVE}/v16'
os.makedirs(V16, exist_ok=True)
R = lambda run: f'{RESULTS}/{run}'
TRAINED = {'v4': json.load(open(f'{ADAPTERS}/final_choice_v4.json'))['adapter'], 'v6': json.load(open(f'{ADAPTERS}/v6_choice.json'))['adapter']}
REP, R22 = f'{DRIVE}/replication', f'{DRIVE}/review22'
FULL = {'val': f'{VAL_V4} {VAL_NEG_V4}', 'ext': EXT_VIEWS, 'ext2': EXT2, 'fresh': FRESH,
        'ext3': f'{REP}/views_external3/test/views_clean.jsonl {REP}/external3/negatives/views_negatives_external3.jsonl',
        'fresh26': f'{R22}/fresh26/views_clean.jsonl {R22}/fresh26/negatives.jsonl', 'main': f'{TEST_VIEWS} {TEST_NEG}'}
need = [f for x in FULL.values() for f in x.split()] + [f'{a}/adapter_config.json' for a in TRAINED.values()]
need += [f'{R(run_name(m, s))}/summary.json' for m in ('base', 'v4', 'v6') for s in FULL if s != 'val']
missing = [f for f in need if not os.path.exists(f)]
if missing:
    raise SystemExit('Missing (has notebook 70 finished?):\n  ' + '\n  '.join(missing))
sh('cd /content/medscope && python -m pytest -q tests/test_blend.py')

# the views to answer: lesion cases (unedited, erased, control edit) and lesion-free images; validation is cut to 120 + 120
order = lambda x: hashlib.sha256(x.encode()).hexdigest()
SETS = {}
for s, files in FULL.items():
    rows = [json.loads(l) for f in files.split() for l in open(f)]
    kinds = {}
    for v in rows:
        kinds.setdefault(v['case_id'], set()).add(v['kind'])
    cases = sorted((c for c, k in kinds.items() if KINDS <= k), key=order)
    free = sorted((v['view_id'] for v in rows if v['kind'] == 'natural_negative'), key=order)
    if s == 'val':
        cases, free = cases[:120], free[:120]
    c, f = set(cases), set(free)
    keep = [v for v in rows if (v['case_id'] in c and v['kind'] in KINDS) or v['view_id'] in f]
    SETS[s] = f'{V16}/views_{s}.jsonl'
    with open(SETS[s] + '.part', 'w') as fh:
        fh.writelines(json.dumps(v) + '\n' for v in keep)
    os.replace(SETS[s] + '.part', SETS[s])
    print(f'{s}: {len(cases)} lesion cases, {len(free)} lesion-free images, {len(keep)} views')

def adapter_of(model):
    if model == 'base':
        return ''
    fam, _, share = model.partition('@')
    if not share:
        return TRAINED[fam]
    out = f'{V16}/adapters/{fam}_{share}'
    if not os.path.exists(f'{out}/adapter_config.json'):
        sh(f'cd /content/medscope && python scripts/blend_adapter.py --adapter {TRAINED[fam]} --share {share} --out {out}')
    return out

def answer(model, s):
    run = run_name(model, s)
    if os.path.exists(f'{R(run)}/summary.json'):
        print(run, 'already done')
        return
    t0, adapter = time.time(), adapter_of(model)
    sh(f'cd /content/medscope && python scripts/evaluate.py --model {QWEN} ' + (f'--adapter {adapter} ' if adapter else '')
       + f'--views {SETS[s]} --vocab-from {FULL[s]} --out {R(run)} --name {run} --split {s} --quant none --batch-size {BATCH}')
    print(f'{run} finished in {round((time.time() - t0) / 60)} min')
"""),
        md("## 1. The six blends on the development sets, and the choice"),
        code(r"""
for m in ('base', 'v4', 'v6'):
    answer(m, 'val')
for s in DEV:
    for m in blends():
        answer(m, s)
arg = lambda names: ' '.join(f'--set "{s}={SETS[s]}"' for s in names)
sh(f'cd /content/medscope && python scripts/blend_check.py choose --results {RESULTS} {arg(DEV)} --out {RESULTS}/r56')
CHOICE = json.load(open(f'{RESULTS}/r56/choice.json'))
"""),
        md("## 2. The chosen blend, tested once"),
        code(r"""
if CHOICE['goes_on']:
    for s in (*CONFIRM, 'main'):
        answer(CHOICE['chosen'], s)
    sh(f'cd /content/medscope && python scripts/blend_check.py confirm --results {RESULTS} {arg((*CONFIRM, "main"))} --out {RESULTS}/r56')
else:
    open(f'{RESULTS}/r56/r56_test.md', 'w').write('No blend was tested: none beat the base and both trained models on the development sets.\n')
    print('No blend beat the base and both trained models: the experiment ends here (Amendment 24).')
"""),
        publish("MedScope report - 71 blends", """
    ('R56: the test', read_text(f'{RESULTS}/r56/r56_test.md')),
    ('R56: the choice', read_text(f'{RESULTS}/r56/r56_choice.md')),
"""),
        md("## Done\n\nTell me when it has finished and I will read it with you."),
        code(DONE_CELL),
    ]


def nb72_rest() -> list[dict]:
    """Notebook 72: what is left of notebook 70 (Amendments 22 and 23) and all of notebook 71 (Amendment 24), in one run.

    Built from the cells of the two notebooks, so the experiments are the same; only the order differs: the API runs go in the
    background while the GPU does the blends and then the MedGemma models."""
    c70, c71 = (["".join(c["source"]) for c in f()] for f in (nb70_review_checks, nb71_blend))
    raw70, raw71 = nb70_review_checks(), nb71_blend()

    def at(cells, text):
        hits = [i for i, c in enumerate(cells) if text in c]
        assert len(hits) == 1, (text, hits)
        return hits[0]

    def swap(cell, *pairs):
        for old, new in pairs:
            assert cell.count(old) == 1, (cell.count(old), old)
            cell = cell.replace(old, new)
        return cell

    # notebook 70's run cell, cut into: start the API runs / the GPU runs / wait for the API runs
    run = c70[at(c70, "with ThreadPoolExecutor(3) as ex:")]
    api, rest = run.split("with ThreadPoolExecutor(3) as ex:\n")
    gpu, wait = rest.split("    print('GPU runs finished; waiting for the API runs')\n")
    start, gpu = gpu.split("    for sets in (NEW + OPS, OLD):", 1)
    gpu = "    for sets in (NEW + OPS, OLD):" + gpu
    local, medical = gpu.split("    for pattern, repo, adapter, batch, has in MEDICAL:", 1)
    medical = "    for pattern, repo, adapter, batch, has in MEDICAL:" + medical
    loop, failed = wait.split("failed = [", 1)
    out = lambda t: textwrap.dedent(t)
    api = swap(api, ("shell=True, cwd='/content/medscope')", "shell=True, cwd='/content/medscope')\n"
                     "        if not done(run):          # no credit left, or the provider is down: do not burn through the rest\n"
                     "            print(f'!!! {p}: {run} did not finish cleanly, so the later {p} runs were not started. Check the credit, '\n"
                     "                  'then Run all again when this notebook has ended.')\n"
                     "            return"))
    start_cell = (api.strip("\n") + "\nif any(not w.done() for w in globals().get('waiting', [])):     # Run all again in the same session\n"
                  "    print('the API runs of this session are still going; they are not started twice')\nelse:\n"
                  + "    POOL = ThreadPoolExecutor(3)\n    " + swap(out(start), ("ex.submit", "POOL.submit")).strip()
                  + "\n    print('the API runs are going in the background')")
    # both notebooks have a SETS: the API runs read notebook 70's while notebook 71's cells run
    b71 = lambda text: re.sub(r"\bSETS\b", "BLEND_SETS", c71[at(c71, text)])
    prep = swap(b71("Amendment 24 missing"), ("has notebook 70 finished?", "see the messages above"))
    keycheck = r"""
# one tiny request to each provider, so that a missing credit shows now and not in the results
def ping(p):
    if p == 'anthropic':
        import anthropic
        client = anthropic.Anthropic()
        client.messages.create(model='claude-sonnet-5-5', max_tokens=16, messages=[{'role': 'user', 'content': 'Say OK'}])
    elif p == 'openai':
        import openai
        client = openai.OpenAI()
        client.models.list()
    else:
        from google import genai
        client = genai.Client(api_key=os.environ['GEMINI_API_KEY'])      # kept in a name: a temporary one closes itself
        next(iter(client.models.list()))
for p in sorted({j[0] for j in JOBS if not done(j[3])}):
    try:
        ping(p)
        print(p, 'answers')
    except Exception as e:
        raise SystemExit(f'{p} does not answer: {str(e)[:300]}\nIf this is about credit, add it, wait a minute, then Run all again.')
"""
    first = at(c70, "## 3. Cost check")
    setup = raw70[1:first]
    for c in setup:                           # the later cells need more memory than a T4 has
        t = "".join(c["source"])
        if "(38 if waiting_gpu else 14)" in t:
            c["source"] = [swap(t, ("(38 if waiting_gpu else 14)", "(38 if waiting_gpu else 20)"), ("'L4 or T4'", "'L4'"), ("an L4 or T4 is enough", "an L4 is enough"))]
            break
    else:
        raise AssertionError("GPU check not found")                    # settings, installs, restores, checks, the new images and the edits
    return [md("""
# MedScope 72: everything that is left, in one run

This does the rest of notebook 70 (review checks) and all of notebook 71 (blends). Everything already finished is kept.
The experiments and rules are the ones in `docs/REVIEW_EXPERIMENTS.md`, Amendments 22, 23 and 24. Nothing is new here
except the order.

1. The missing Claude and Gemini answers run **in the background**.
2. At the same time the GPU runs the **blends** (notebook 71), then **MedGemma**.
3. At the end it writes the readings of both notebooks.

**Before you start:** add about **$60 of Anthropic credit**. Step 3 checks that every provider answers and stops with a clear
message if one does not.

**Runtime:** an A100, about 7 to 10 hours. After a disconnect, Run all again: nothing finished is repeated.

**Secrets:** `GITHUB_TOKEN`, `HF_TOKEN`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.
""" + SECRETS_NOTE),
        *setup,
        md("## 3. Cost check, credit check, and the API runs in the background"),
        code(c70[at(c70, "from medscope.api_policy import measured_cost_per_view\ndef per_view")]), code(keycheck), code(start_cell),
        md("## 4. Any unfinished run of our own models"), code(out(local)),
        md("## 5. The blends (Amendment 24): six blends on the development sets, and the choice"),
        code(prep), code(b71("answer(m, 'val')")),
        md("## 6. The chosen blend, tested once"), code(b71("if CHOICE['goes_on']:")), raw71[at(c71, "MedScope report - 71 blends")],
        md("## 7. MedGemma"),
        code(r"""
# download first, with waits: Hugging Face sometimes answers 429 (too many requests) for a few minutes
from huggingface_hub import snapshot_download
for repo in sorted({m[1] for m in MEDICAL if not all(done(m[0].format(s)) for s in m[4])}):
    for wait in (30, 60, 120, 300, 600, 0):
        try:
            snapshot_download(repo, max_workers=2, ignore_patterns=['*.gguf', 'original/*'])
            print(repo, 'downloaded')
            break
        except Exception as e:
            print(f'{repo}: {type(e).__name__}: {str(e)[:200]}' + (f'; trying again in {wait} s' if wait else '; giving up for now'))
            time.sleep(wait)
"""), code(out(medical)),
        md("## 8. Wait for the API runs"),
        code("print('GPU runs finished; waiting for the API runs')\n" + out(loop) + "failed = [" + failed),
        code(c70[at(c70, "ACCEPT_MISSING = False")]),
        md("## 9. R51: time and memory on this GPU"), *raw70[at(c70, "## 4. R51: time and memory") + 1:at(c70, "## 5. The readings (R44")],
        md("## 10. The readings of the review checks"), *raw70[at(c70, "## 5. The readings (R44") + 1:],
    ]


NOTEBOOKS = {
    "00_sync_drive_to_hf.ipynb": nb00_sync,
    "01_build_slake_views.ipynb": nb01,
    "02_baselines.ipynb": nb02,
    "02b_natural_negatives.ipynb": nb02b,
    "03_sft.ipynb": nb03,
    "04_merge.ipynb": nb04,
    "05_rl_grpo.ipynb": nb05,
    "07_more_datasets.ipynb": nb07,
    "08_sft_v2.ipynb": nb08,
    "09_rejection_sampling.ipynb": nb09,
    "10_final_eval_export.ipynb": nb10,
    "11_generalization.ipynb": nb11_generalization,
    "12_frontier_models.ipynb": nb12_frontier,
    "13_paper_tables.ipynb": nb13_paper_tables,
    "14_ablation.ipynb": nb14_ablation,
    "15_sft_v3_replay.ipynb": nb15_sft_v3,
    "16_robustness.ipynb": nb16_robustness,
    "17_frontier_checks.ipynb": nb17_frontier_checks,
    "18_seeds.ipynb": nb18_seeds,
    "19_release.ipynb": nb19_release,
    "20_fairness.ipynb": nb20_fairness,
    "21_medgemma.ipynb": nb21_medgemma,
    "22_v4_data.ipynb": nb22_v4_data,
    "23_v4_train.ipynb": nb23_v4_train,
    "24_v4_everywhere.ipynb": nb24_v4_eval,
    "24c_frontier_only.ipynb": nb24c_frontier,
    "24r_report.ipynb": nb24r_report,
    "25_v4_recipe.ipynb": nb25_v4_recipe,
    "25a_parts_2_3.ipynb": nb25_part("2+3", "no CF with matched 'absent' answers, and erasures only (seed 0)"),
    "25b_parts_4_5.ipynb": nb25_part("4+5", "MedGemma 1.5 4B with and without counterfactual views"),
    "25c_parts_6_7.ipynb": nb25_part("6+7", "seed 1 with and without counterfactual views"),
    "25d_parts_8_9.ipynb": nb25_part("8+9", "seed 2 with and without counterfactual views"),
    "25e_parts_2_to_5.ipynb": nb25_part("2+3+4+5", "four jobs on one GPU: no CF with matched 'absent' answers, "
                                                   "erasures only, MedGemma with and without CF"),
    "25f_parts_6_to_9.ipynb": nb25_part("6+7+8+9", "four jobs on one GPU: seeds 1 and 2, with and without CF"),
    "25g_seeds.ipynb": nb25_part("6+9", "seed 1 with CF and seed 2 without CF, both at once (about 7 hours on an A100)"),
    "25h_ablations.ipynb": nb25_part("2,3", "no CF with matched 'absent' answers (resumes from its checkpoint, then its "
                                     "tests), then the held-out inpainting tests of the erasures-only arm (about 3.5 hours)"),
    "26_siim_fullres.ipynb": nb26_siim_fullres,
    "26L_siim_fullres_local.ipynb": nb26_local,
    "26b_pneumothorax_diagnosis.ipynb": nb26b_diagnosis,
    "27_v41_pneumothorax_fix.ipynb": nb27_v41,
    "28_reader_study.ipynb": nb28_reader_study,
    "29_review_checks.ipynb": nb29_review,
    "30_audit_package.ipynb": nb30_audit,
    "31_crosswalk.ipynb": nb31_crosswalk,
    "32_comparator_sensitivity.ipynb": nb32_comparators,
    "33a_v5_unmatched.ipynb": nb33_v5("unm"),
    "33b_v5_dpo.ipynb": nb33_v5("dpo"),
    "33r_v5_report.ipynb": nb33_v5("report"),
    "34a_v6_recipe_dpo.ipynb": nb34_v6("cfdpo"),
    "34b_v6_dpo_seed1.ipynb": nb34_v6("dpo_s1"),
    "34c_v6_dpo_seed2.ipynb": nb34_v6("dpo_s2"),
    "34r_v6_report.ipynb": nb34_v6("report"),
    "35a_cmcc_smoke.ipynb": nb35_cmcc_smoke,
    "36a_v7_cmcc_seed0.ipynb": nb36_v7("a"),
    "36b_v7_cmcc_seed1.ipynb": nb36_v7("b"),
    "36c_v7_cmcc_seed2.ipynb": nb36_v7("c"),
    "36r_v7_report.ipynb": nb36_v7("r"),
    "37_review_analyses.ipynb": nb37_review,
    "38_recipe_heldout_seeds.ipynb": nb38_recipe_heldout_seeds,
    "39a_pilot_vision_adapters.ipynb": nb39_pilot("a"),
    "39b_pilot_grpo.ipynb": nb39_pilot("b"),
    "39c_check_vision_arm.ipynb": nb39c_check,
    "39d_pilot_vision_retry.ipynb": nb39_pilot("d"),
    "40_mas_pilot.ipynb": nb40_mas,
    "41_mas2_retry.ipynb": nb41_mas2,
    "42a_screen_stage_a.ipynb": nb42a_screen,
    "42b_screen_stage_b.ipynb": nb42b_screen,
    "43_reader_verified.ipynb": nb43_reader_verified,
    "44_framework_stage0.ipynb": nb44_fw_stage0,
    "44b_framework_stage0_generated.ipynb": nb44b_fw_stage0_gen,
    "44c_framework_stage0_base.ipynb": nb44c_fw_stage0_base,
    "45_framework_stage1_screen.ipynb": nb45_fw_stage1,
    "46_paper_orchestra.ipynb": nb46_paper_orchestra,
    "47_review_measurements.ipynb": nb47_review_measure,
    "48_review_arms.ipynb": nb48_review_arms,
    "49_expert_readers.ipynb": nb49_expert_readers,
    "50_review_checks2.ipynb": nb50_review_checks2,
    "51_v42_rebalanced.ipynb": nb51_v42,
    "52_natural_pairs.ipynb": nb52_natural_pairs,
    "53_release_and_checks.ipynb": nb53_bulletproof,
    "53c_cxr_corrected.ipynb": nb53c_cxr_corrected,
    "54a_v5_data.ipynb": nb54a_v5_data,
    "54b_v5_train.ipynb": nb54b_v5_train,
    "54p_v5_peek.ipynb": nb54p_peek,
    "55a_question_type_image_blind.ipynb": nb55a_review7_checks,
    "55b_v5_leave_one_centre_out.ipynb": nb55b_loco,
    "55c_cf_x_natural_pairs.ipynb": nb55c_factorial,
    "56_look_reward.ipynb": nb56_look,
    "57_chexthought_access.ipynb": nb57_chexthought,
    "57b_chexthought_stats.ipynb": nb57b_chexthought_stats,
    "58_release_v5.ipynb": nb58_release_v5,
    "59_chexthought_pneumothorax.ipynb": nb59_chexthought_pneumothorax,
    "60_final_model_v6.ipynb": nb60_final_model,
    "60r_final_model_v6_runpod.ipynb": nb60_runpod,
    "61_paper_checks.ipynb": nb61_paper_checks,
    "62_strengthen.ipynb": nb62_strengthen,
    "63_vcd_readers.ipynb": nb63_vcd_readers,
    "64_pairs_intervals_placements.ipynb": nb64_pairs_intervals_placements,
    "65_outside_benchmarks.ipynb": nb65_outside_benchmarks,
    "66_screen_bases.ipynb": nb66_screen_bases,
    "67_twin_training.ipynb": nb67_twin_training,
    "68_confirm_twin.ipynb": nb68_confirm_twin,
    "69_plain_check.ipynb": nb69_plain_check,
    "70_review_checks.ipynb": nb70_review_checks,
    "71_blend.ipynb": nb71_blend,
    "72_rest_of_70_and_71.ipynb": nb72_rest,
    "25r_report.ipynb": nb25_part("report", "the summaries, paired tests and report (CPU; run after 25g and 25h)"),
}


def main() -> None:
    for name, fn in NOTEBOOKS.items():
        nb = {"cells": fn(), "nbformat": 4, "nbformat_minor": 0,
              "metadata": {"accelerator": "GPU", "colab": {"provenance": []},
                           "kernelspec": {"display_name": "Python 3", "name": "python3"},
                           "language_info": {"name": "python"}}}
        (HERE / name).write_text(json.dumps(nb, indent=1))
        print("wrote", name)


if __name__ == "__main__":
    main()
