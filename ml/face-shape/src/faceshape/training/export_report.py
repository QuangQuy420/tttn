"""Step `make export-report`: copy a run's report into an exported version folder (plan 2026-11-30).

`copy_report` (also called by `make export`) copies whichever report files of a run exist -
`confusion_*.png`, `calibration_*.png`, `metrics_*.json`, `classification_report_*.txt`, `summary.md` -
into `<version>/report/`, so the admin page of face-processing-service can show them. Bundle guards:
each file <= 1 MB, all files together <= 5 MB, names lowercase `[a-z0-9_]` + extension.

`main()` back-fills the report of a version exported before this step existed (v1, v2): the folder must
already hold `model_card.json`; `model.joblib` / `model_card.json` are never touched. `--version` must
start with `<run-name>-`, and `metrics_<algo>.json` accuracy / macro-F1 must be present and equal the card's
test values (the report belongs to that model). The bundle guards run before an existing `report/` is
touched; a copy error removes only `report/`.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from faceshape.common import build_parser, fail, parse, require_file

REPORT_DIR = "report"
_REPORT_PATTERNS = ("confusion_*.png", "calibration_*.png", "metrics_*.json", "classification_report_*.txt", "summary.md")
_REPORT_NAME = re.compile(r"[a-z0-9_]+\.(png|json|txt|md)")
_MAX_FILE_BYTES = 1024**2
_MAX_TOTAL_BYTES = 5 * 1024**2
# Same pattern as the service's admin API (`GET /admin/models/{version}`).
_VERSION = re.compile(r"v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*")


def report_files(out_dir: Path) -> list[Path]:
    """The existing report files of one run (missing ones are skipped), after the bundle guards."""
    files = sorted({path for pattern in _REPORT_PATTERNS for path in out_dir.glob(pattern) if path.is_file()})
    total = 0
    for path in files:
        if not _REPORT_NAME.fullmatch(path.name):
            fail(f"Report file name {path.name!r} must be lowercase [a-z0-9_] + extension.")
        size = path.stat().st_size
        if size > _MAX_FILE_BYTES:
            fail(f"{path} is {size / 1024**2:.2f} MB, above the 1 MB limit of a report file.")
        total += size
    if total > _MAX_TOTAL_BYTES:
        fail(f"The report of {out_dir} is {total / 1024**2:.2f} MB, above the 5 MB limit of a report bundle.")
    return files


def copy_report(out_dir: Path, version_dir: Path) -> int:
    """Copy the report of `out_dir` into `<version_dir>/report/` (replaced); returns the file count."""
    return _copy_files(report_files(out_dir), version_dir)


def _copy_files(files: list[Path], version_dir: Path) -> int:
    """Replace `<version_dir>/report/` with `files` (already through the bundle guards)."""
    target = version_dir / REPORT_DIR
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    for path in files:
        shutil.copy2(path, target / path.name)
    return len(files)


def _check_consistency(out_dir: Path, run_name: str, version: str, card: dict) -> None:
    if not version.startswith(f"{run_name}-"):
        fail(f"--version {version!r} does not start with the run name {run_name!r} + '-'.")
    algo = version.rsplit("-", 1)[1]
    metrics_path = out_dir / f"metrics_{algo}.json"
    require_file(metrics_path, "Run `make evaluate` first.")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    card_metrics = card.get("metrics")
    card_metrics = card_metrics if isinstance(card_metrics, dict) else {}
    for report_key, card_key in (("accuracy", "test_accuracy"), ("macro_f1", "test_macro_f1")):
        if metrics.get(report_key) is None or card_metrics.get(card_key) is None:
            fail(f"{metrics_path.name} or the card of {version} has no {report_key} / {card_key} to compare.")
        if metrics.get(report_key) != card_metrics.get(card_key):
            fail(
                f"{metrics_path.name} {report_key}={metrics.get(report_key)} differs from the card's "
                f"{card_key}={card_metrics.get(card_key)} - this report is not the one of {version}."
            )


def main() -> None:
    parser = build_parser("Copy a run's report into an existing exported version folder.")
    parser.add_argument("--out-dir", type=Path, required=True, help="report folder (reports/runs/<run>)")
    parser.add_argument("--run-name", required=True, help="run name v<N>-<data>-<YYYYMMDD>")
    parser.add_argument("--version", required=True, help="exported model id <run-name>-<algo>")
    parser.add_argument("--export-dir", type=Path, default=None, help="override training.export_dir")
    args, config, _ = parse(parser)
    if not _VERSION.fullmatch(args.version):
        fail(f"--version {args.version!r} must look like <run-name>-<algo> (lowercase).")
    export_dir = args.export_dir or Path(config["training"]["export_dir"])
    version_dir = export_dir / args.version
    card_path = version_dir / "model_card.json"
    require_file(card_path, "Export the model first (`make export`).")
    card = json.loads(card_path.read_text(encoding="utf-8"))
    _check_consistency(args.out_dir, args.run_name, args.version, card)
    # Guards first: a too-large / badly named file never removes the existing report/.
    files = report_files(args.out_dir)

    try:
        count = _copy_files(files, version_dir)
    except OSError:
        shutil.rmtree(version_dir / REPORT_DIR, ignore_errors=True)
        raise
    print(f"Copied {count} report files of {args.out_dir} to {version_dir / REPORT_DIR}.")


if __name__ == "__main__":
    main()
