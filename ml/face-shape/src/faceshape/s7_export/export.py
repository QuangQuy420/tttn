"""Step `make export`: copy the calibrated best model into the service (AC11, AC12).

Writes `<export-dir>/<version>/model.joblib` (the `CalibratedClassifierCV` of the best algorithm by
`training.selection` - only sklearn/xgboost objects) and `model_card.json`. Version = `<run-name>-<algo>`
(`--run-name` = the run folder name `v<N>-<data>-<YYYYMMDD>`, e.g. `v2-full-real-20261005` -> `v2-full-real-20261005-svm`).
Metrics come from `metrics_<algo>.json` written by `make evaluate` (the test set is not re-run).
Fails when `model.joblib` is larger than `training.max_model_mb`. `--export-dir` overrides
`training.export_dir` (the sample run writes to `data/runs/sample/export`).
Plan 2026-11-30: refuses an existing version folder (an exported model is never overwritten), writes
`trained_at` (= `created_at` of the run's tuning.json, when present) into the card, and copies the run's
report into `<version>/report/` (see export_report.py); any failure removes the new version folder.
"""
from __future__ import annotations

import json
import platform
import re
import shutil
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version as package_version
from pathlib import Path
from typing import Any

import pandas as pd

from app.ml.face_features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from faceshape.common import DataPaths, build_parser, fail, parse, require_file
from faceshape.s7_export.export_report import REPORT_DIR, copy_report
from faceshape.s5_training.shared import ALGO_NAMES, class_names, label_order, load_calibration, load_tuning, model_path, select_best

_LIBRARIES = {"sklearn": "scikit-learn", "numpy": "numpy", "scipy": "scipy", "joblib": "joblib", "xgboost": "xgboost", "mediapipe": "mediapipe"}
# Run name `v<N>-<data>-<YYYYMMDD>`; the model id must fit `face_analyses.model_version` (String(64)).
_RUN_NAME = re.compile(r"v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*-[0-9]{8}")
_RUN_NAME_MAX = 60


def _library_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {"python": platform.python_version()}
    for key, dist in _LIBRARIES.items():
        try:
            versions[key] = package_version(dist)
        except PackageNotFoundError:
            versions[key] = None
    return versions


def _data_summary(paths: DataPaths) -> dict[str, Any]:
    require_file(paths.splits_csv, "Run `make split` first.")
    splits = pd.read_csv(paths.splits_csv, dtype=str)
    counts = pd.crosstab(splits["label"], splits["split"])
    return {
        "counts": {split: {label: int(n) for label, n in counts[split].items()} for split in counts.columns},
        "n_images": len(splits),
        "n_persons": int(splits["person_id"].nunique()),
        "persons_per_split": {s: int(n) for s, n in splits.groupby("split")["person_id"].nunique().items()},
    }


def main() -> None:
    parser = build_parser("Export the calibrated best model + model_card.json.")
    parser.add_argument("--out-dir", type=Path, required=True, help="report folder (reports/runs/<run>)")
    parser.add_argument("--models-dir", type=Path, required=True, help="model folder (data/runs/<run>/models)")
    parser.add_argument("--run-name", required=True, help="run name v<N>-<data>-<YYYYMMDD>; model id = <run-name>-<algo>")
    parser.add_argument("--export-dir", type=Path, default=None, help="override training.export_dir")
    args, config, paths = parse(parser)
    if not _RUN_NAME.fullmatch(args.run_name) or len(args.run_name) > _RUN_NAME_MAX:
        fail(f"--run-name {args.run_name!r} must look like v<N>-<data>-<YYYYMMDD> (lowercase, max {_RUN_NAME_MAX} chars).")
    import joblib

    cfg = config["training"]
    export_dir = args.export_dir or Path(cfg["export_dir"])
    tuning = load_tuning(args.out_dir)
    algo = select_best(config, args.out_dir)
    calibration = load_calibration(args.out_dir)["algos"][algo]
    metrics_path = args.out_dir / f"metrics_{algo}.json"
    require_file(metrics_path, "Run `make evaluate` first.")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    source = model_path(args.models_dir, algo)
    require_file(source, "Run `make train` first.")
    model = joblib.load(source)

    now = datetime.now(timezone.utc)
    model_version = f"{args.run_name}-{algo}"
    target = export_dir / model_version
    if target.exists():
        fail(f"{target} already exists - an exported version is never overwritten (pick a new --run-name).")
    target.mkdir(parents=True)
    # From here on the folder is ours (the exists-guard ran first): any failure removes it.
    try:
        model_file = target / "model.joblib"
        joblib.dump(model, model_file, compress=3)
        size_mb = model_file.stat().st_size / 1024**2
        max_mb = float(cfg["max_model_mb"])
        if size_mb > max_mb:
            fail(f"{model_file} is {size_mb:.2f} MB, above training.max_model_mb={max_mb:g} - limit the model size.")

        card: dict[str, Any] = {
            "version": model_version,
            "created_at": now.isoformat(timespec="seconds"),
            "algorithm": ALGO_NAMES[algo],
            "estimator": f"CalibratedClassifierCV(FrozenEstimator({type(model.estimator.estimator).__name__}), method={cfg['calibration']})",
            "calibration": {"method": cfg["calibration"], "sample_weight": cfg.get("calibration_weight")},
            "selection": cfg.get("selection", "tuning_cv"),
            "best_params": tuning["algos"][algo]["best_params"],
            "classes": class_names(model, label_order(config)),
            "feature_names": list(FEATURE_NAMES),
            "feature_schema_version": FEATURE_SCHEMA_VERSION,
            "metrics": {
                "cv_macro_f1": tuning["algos"][algo]["cv_macro_f1"],
                "cv_macro_f1_calibrated": calibration.get("cv_macro_f1_calibrated"),
                "cv_macro_f1_calibrated_std": calibration.get("cv_macro_f1_calibrated_std"),
                "cv_folds": tuning["cv_folds"],
                "test_accuracy": metrics["accuracy"],
                "test_macro_f1": metrics["macro_f1"],
                "test_brier": metrics.get("test_brier"),
                "n_test": metrics["n_test"],
                "per_class": metrics["per_class"],
            },
            "training_data_summary": _data_summary(paths),
            "library_versions": _library_versions(),
            "model_size_mb": round(size_mb, 3),
        }
        # Training time of the run (the card's `created_at` is the export time).
        if tuning.get("created_at"):
            card["trained_at"] = tuning["created_at"]
        (target / "model_card.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
        n_report = copy_report(args.out_dir, target)
    except BaseException:
        shutil.rmtree(target, ignore_errors=True)
        raise
    print(f"Exported {ALGO_NAMES[algo]} as {model_version} ({size_mb:.2f} MB) to {target} with {n_report} report files in {REPORT_DIR}/.")


if __name__ == "__main__":
    main()
