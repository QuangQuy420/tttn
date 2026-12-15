# ml/

Offline machine-learning work for the Smart Eyewear thesis. Not a service: nothing here runs in
Docker Compose.

- `face-shape/` - face-shape dataset pipeline (plan 06): download -> manifest + relabel -> dedup ->
  pseudo-identities -> MediaPipe landmarks -> geometric features -> identity-aware split -> dataset card.
- `recommendation/` - behavior simulator + ranking dataset (plan 09) and the PreferenceScore
  train / evaluate / export steps (plan 10) for the personalized ranker,
  see the `recommendation/` section at the end.

The feature code is **not** in this folder: the scripts import
`face-processing-service/app/ml/face_features.py`, so training and the `/analyze` endpoint use the
same function (train/serve parity). The Makefile sets `PYTHONPATH=../../face-processing-service:src`.

## Quick start (first time)

All commands run from `ml/face-shape/`.

### 1. System libraries (once per machine, needs sudo)

```bash
sudo apt install -y libgles2 libegl1
```

MediaPipe's FaceLandmarker loads GLES/EGL (the service Dockerfile installs the same packages).
Without them `make landmarks` fails with
`OSError: libGLESv2.so.2: cannot open shared object file`.

### 2. Python 3.11 venv

The machine's default Python may be newer; mediapipe/insightface wheels target 3.11, so use a
dedicated venv in `ml/face-shape/.venv/` (git-ignored). `uv` downloads Python 3.11 if needed.

```bash
cd ml/face-shape
uv venv -p 3.11 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
```

The Makefile uses `.venv/bin/python` automatically when it exists, so `make` works even without
activating the venv (override with `make all PYTHON=...`).

If `insightface` fails to build (needs a C++ compiler: `sudo apt install build-essential`), install
`face_recognition` instead and set `identity.backend: face_recognition` in `config.yaml`.

### 3. API keys

```bash
cp .env.example .env   # then fill in the two keys
```

The Makefile loads `.env` (git-ignored) automatically, so no `export` is needed.

- **Kaggle:** https://www.kaggle.com/settings -> API Tokens -> *Generate New Token* ->
  `KAGGLE_API_TOKEN=KGAT_...`. Saving the token to `~/.kaggle/access_token` (`chmod 600`) or the
  legacy `~/.kaggle/kaggle.json` also works.
- **Roboflow:** free account -> https://app.roboflow.com/settings/api -> `ROBOFLOW_API_KEY=...`.
  Without a key, export the dataset from its Universe page in *Folder Structure* format and put the
  zip (or extracted folders) in `data/inputs/raw/roboflow/<slug>/`; `make download` extracts it.

### 4. Download the data

```bash
make model      # MediaPipe model -> .cache/face_landmarker.task (~4 MB)
make download   # datasets -> data/inputs/raw/ (~720 MB: niten19 + the DIAMOND sources)
make manifest   # list the images actually used -> data/datasets/full-real/interim/sources.csv
```

`make manifest` prints the image count per class; expect 1,000 for each niten19 class and ~175
DIAMOND. Sources already in `data/inputs/raw/` are skipped, so re-running is cheap (`make all` and
`make sample` also run these three steps first).

### 5. Run the pipeline

```bash
make sample   # quick end-to-end check on ~100 images (outputs in data/datasets/sample/)
make all      # full run -> data/datasets/full-real/processed/{features.parquet,splits.csv} + reports/dataset/dataset_card.md
```

The first `make identity` also downloads the InsightFace `buffalo_l` weights (~300 MB, into
`~/.insightface/`). `make identity` and `make landmarks` run on CPU and take a while on ~5,000
images. Run `make sample` first: it shows a setup problem in minutes instead of after the long run.

After `make all`, read `reports/dataset/dataset_card.md` and check the per-class counts, the DIAMOND
shortfall and the rejection reasons (see Q3 in the plan if `yaw_exceeded` rejects > 15%).

## Data sources (`config.yaml` -> `sources`)

| source | classes used | images | license |
|---|---|---|---|
| Kaggle `niten19/face-shape-dataset` | HEART, OBLONG, OVAL, ROUND, SQUARE | 1,000 per class | unclear -> research use only |
| Kaggle `minhquangbui/face-shapes` (`kaggle_extra`) | DIAMOND only | 64 | not stated -> research use only |
| Kaggle `lucifierx/face-shape-classification` (`kaggle_extra`) | DIAMOND only | 12 | not stated -> research use only |
| Roboflow `face-detection-beautysense/face-shape-real-lagcm` v4 | DIAMOND only | 100 | CC BY 4.0 |

- A source's `keep_classes` limits which classes it adds; other class folders are ignored by
  `make manifest` (you may delete them from `data/inputs/raw/`, it changes nothing).
- Roboflow `plant-id/shape-face-oumca` is **excluded**: every version is stretched to 640x640,
  which distorts the length/width geometry the features measure.
- No public source has ~1,000 clean Diamond images, so DIAMOND stays the minority class
  (~170 before landmark filtering, below the plan's 200 minimum - the dataset card states it).
- When adding a Roboflow source, pick a version exported **without augmentations** (flip, rotate,
  ...): augmented copies inflate class counts. Dedup removes mirrored copies, not every augmentation.

## Steps

Every step is also a module: `python -m faceshape.<step folder>.<module> --config config.yaml --data-dir data/datasets/full-real`
(`--help` lists the options; `download`/`manifest` also take `--raw-dir`, `calibrate`/`evaluate`/`export` take
`--models-dir`). Code layout under `face-shape/src/faceshape/` (step -> folder -> files):

| step | folder | files |
|---|---|---|
| - | `common.py` (package root) | shared config / `DataPaths` / CLI helpers used by every step |
| 1. Sources | `s1_sources/` | `download`, `manifest`, `sample` |
| 2. Cleaning | `s2_cleaning/` | `contact_sheet`, `dedup`, `extract_landmarks` |
| 3. Split | `s3_split/` | `identity`, `split`, `dataset_card` |
| 4. Features | `s4_features/` | `build_features` |
| 5. Training | `s5_training/` | `tune`, `calibrate`, `shared` (dataset loading, estimators, best-model helpers) |
| 6. Evaluation | `s6_evaluation/` | `evaluate`, `baselines` (rule-based), `ablation`, `test_probabilities`, `compare` |
| 7. Export | `s7_export/` | `export`, `export_report` |
| - | `experiments/` | `curated` (datasets of v3-v5) |

| make target | module | output (under the dataset `data/datasets/full-real/`; `download` under `data/inputs/`) |
|---|---|---|
| `model` | - | `.cache/face_landmarker.task` (same `float16/1` model as the service Dockerfile) |
| `download` | `s1_sources.download` | `raw/niten19/`, `raw/<kaggle_extra dir>/`, `raw/roboflow/<slug>/` |
| `manifest` | `s1_sources.manifest` | `interim/sources.csv`, `interim/manifest_rejections.csv` |
| `review` | `s2_cleaning.contact_sheet` | `interim/review/<CLASS>.html` (see `face-shape/docs/labeling-checklist.md`) |
| `dedup` | `s2_cleaning.dedup` | `interim/dedup.csv` |
| `identity` | `s3_split.identity` | `interim/identity.csv`, `interim/identity_calibration.json` |
| `landmarks` | `s2_cleaning.extract_landmarks` | `interim/landmarks.npz`, `interim/rejections.csv` |
| `features` | `s4_features.build_features` | `processed/features.parquet` |
| `split` | `s3_split.split` | `processed/splits.csv` |
| `card` | `s3_split.dataset_card` | `reports/dataset/dataset_card.md`, `reports/dataset/class_balance.png` (committed; `CARD_DIR=` changes the folder) |

### Pipeline map (which file is which ML stage)

The folder numbers are reading order, not exact run order: `make all` runs `identity` (s3) before
`landmarks` (s2), and `features` (s4) before `split` / `card` (s3). The serving step lives in
`face-processing-service/app/services/`. Read this table top to bottom to follow one model from raw
images to the service. Run order: `make all` (= `model download manifest review dedup identity
landmarks features split card`), then `make train evaluate export`.

| # | ML stage | make target | file (under `src/faceshape/` unless a path is given) |
|---|---|---|---|
| 1 | Problem + metric | - | `config.yaml` (`classes`, thresholds, seeds; the tuning metric is macro-F1) |
| 2 | Collect data | `download` | `s1_sources/download.py` |
| 3 | Label | `manifest`, `review` | `s1_sources/manifest.py` (label = class folder name, mapped by `class_map`), `s2_cleaning/contact_sheet.py` (HTML sheets for the manual check, `relabels.csv`) |
| 4 | Clean | `dedup`, `landmarks` | `s2_cleaning/dedup.py` (duplicates), `s2_cleaning/extract_landmarks.py` (rejects `no_face`, `multi_face`, `small_face`, `yaw_exceeded`, ...) |
| 5 | Features | `landmarks`, `features` | `s2_cleaning/extract_landmarks.py` (478 landmarks), `s4_features/build_features.py` (20 features) -> calls `face-processing-service/app/ml/face_features.py` |
| 6 | Split train / val / test | `identity`, `split`, `card` | `s3_split/identity.py` (person ids, so one person stays in one split), `s3_split/split.py`, `s3_split/dataset_card.py` (summary of steps 2-6) |
| 7 | Baseline | inside `evaluate` | `s6_evaluation/baselines.py` (two rule-based methods, no make target of their own) |
| 8 | Choose the algorithm | `train` | `s5_training/shared.py` (the SVM / RF / XGBoost estimators, `select_best`) |
| 9 | Tune hyperparameters | `train` (1/2) | `s5_training/tune.py` + `config.yaml` -> `training.grids` |
| 10 | Calibrate probabilities | `train` (2/2), `calibrate` | `s5_training/calibrate.py` |
| 11 | Score the test split (once) | `evaluate`, `test-probabilities` | `s6_evaluation/evaluate.py`, `s6_evaluation/test_probabilities.py` (read-only second pass, input of the `ml/recommendation` hybrid experiment) |
| 12 | Package for the service | `export`, `export-report` | `s7_export/export.py`, `s7_export/export_report.py` |
| 13 | Experiments + new versions | `ablation`, `curated-*` | `s6_evaluation/ablation.py` (which features matter; CV on train+val, never test), `experiments/curated.py` (datasets of v3-v5), `s6_evaluation/compare.py` (v2 vs v3-v5) |

Helpers that are not a stage: `common.py` (config, paths, CLI), `s1_sources/sample.py` (`make sample`).

- `make all` runs every step in order; you can also re-run a single step (e.g. `make split`).
- `make sample` builds the full manifest, then runs the later steps on a seeded, class-stratified
  ~100-image subset in `data/datasets/sample/` (card in `data/runs/sample/reports/` via `CARD_DIR`), so full outputs
  are not overwritten.
- `data/inputs/raw/` is only the download mirror: later steps read `interim/sources.csv`, not the raw
  folders.
- Manual label fixes: open `data/datasets/full-real/interim/review/<CLASS>.html`, write
  `data/datasets/full-real/interim/review/relabels.csv` (`image_id,new_label|DROP`) and re-run from `make manifest`.

`data/` layout (plan 2026-10-19):

```
data/
  inputs/raw/         downloaded images (make download)
  inputs/curated/     filtered real + generated images (plan 2026-10-18, see its README.md)
  datasets/<name>/    one dataset = interim/ + processed/ (full-real, synth, curated-real,
                      curated-real-synth, full-real-synth, sample)
  runs/<run>/models/  calibrated models of one training run (same name as reports/runs/<run>/);
                      runs/sample/ = scratch outputs of the sample runs (reports/, models/, export/)
  logs/
```

Everything under `data/` and `.cache/` (images, landmarks, parquet, model) and `.env` is
git-ignored; only code, config, docs and `reports/` are committed (`reports/README.md` indexes every
training run; `make train evaluate ablation export` need `RUN_NAME=v<N>-<data>-<YYYYMMDD>`, which also puts the
models in `data/runs/<RUN_NAME>/models/`).
Thresholds, class map and seeds are in `face-shape/config.yaml`.

### Export + report bundle (plan 2026-11-30)

`make export DATA=<dataset> RUN_NAME=<run>` writes `face-processing-service/models/face_shape/<run>-<algo>/`
with `model.joblib`, `model_card.json` and a `report/` folder, which the admin page "Model AI" shows:

- It refuses a version folder that already exists (an exported model is never overwritten - pick a new `RUN_NAME`).
- The card gets `trained_at` = `created_at` of `reports/runs/<run>/tuning.json` (the training time; `created_at`
  of the card is the export time). Older cards (v1, v2) have no `trained_at`; the service then shows `created_at`.
- `report/` = whichever of `confusion_*.png`, `calibration_*.png`, `metrics_*.json`, `classification_report_*.txt`
  and `summary.md` exist in `reports/runs/<run>/` (missing files are skipped). Guards: each file <= 1 MB, the
  whole bundle <= 5 MB, names lowercase `[a-z0-9_]` + extension. Any failure after the folder is created
  removes the new version folder.

`make export-report RUN_NAME=<run> VERSION=<run>-<algo>` copies the same bundle into an **already exported**
version folder (used for v1 and v2, exported before the bundle existed). It never touches `model.joblib` /
`model_card.json`, replaces an existing `report/`, and checks that `VERSION` starts with `RUN_NAME-` and that
`metrics_<algo>.json` accuracy / macro-F1 are present and equal the card's test values. The bundle guards run
before an existing `report/` is touched; a copy error removes only `report/`.

The five committed versions: `v1-full-real-20260930-svm`, `v2-full-real-20261005-svm`, `v3-curated-real-20261018-svm`,
`v4-curated-real-synth-20261018-svm`, `v5-full-real-synth-20261019-xgb` (XGBoost: its `classes_` are the integers
`0..5`, mapped to the card's `classes` by the service; it needs `xgboost==3.2.0` installed).

## recommendation/

Behavior simulator + dataset builder (plan 09) and PreferenceScore training (plan 10) for AI 2.
Same conventions as `face-shape/`: its own Python 3.11 venv in `ml/recommendation/.venv/`, `python -m recsys.<step folder>.<module>` modules, Makefile with
`PYTHONPATH=../../recommendation-service:src` - the features come from
`recommendation-service/app/ml/features.py` (train/serve parity).

```bash
cd ml/recommendation
uv venv -p 3.11 .venv && uv pip install -p .venv/bin/python -r requirements.txt
make all CATALOG_SOURCE=seed   # simulate -> dataset -> reports/dataset_card.{md,json}, offline
make train evaluate            # LR / RF / XGBoost (+ baselines) -> reports/preference_results.{md,csv,json}
make export RUN_NAME=v1-sim-20261110   # best model -> recommendation-service/models/preference/<run>-<algo>/
```

`make publish` / `make export-real` need the running stack (`docker compose` in `infra/`). Details
(catalog sources, env vars, AC checks, the train / evaluate protocol) in `recommendation/README.md`.
