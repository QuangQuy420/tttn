"""Step `make export-report`: copy the evaluation report into an exported version folder.

The report bundle lives next to the model, in `<export-dir>/<version>/report/`, so it ships in
the service image and always belongs to that version (admin "Model AI" page). All bundle files
are flat, lowercase `[a-z0-9_]` + extension:

- from `make evaluate` (`--reports-dir`, default `reports/`): `preference_results.json`,
  `preference_results.md`, `figures/*.png` (flattened) - also copied by `make export`;
- from `make experiment-hybrid` (`--hybrid-dir`, default `reports/hybrid/`, run AFTER export):
  `figures/*.png` -> `hybrid_*.png`, `results.json` -> `hybrid_results.json`,
  `SUMMARY.md` -> `hybrid_summary.md`.

Missing source files are skipped. Guards: each file <= 1 MB, the whole bundle <= 5 MB (separate
from the model-file limit of `make export`). Stale checks: `all_users[<best>]` of
`preference_results.json` must equal the card's `metrics.test`; the hybrid files are copied only
when the last part of `results.json` `settings.model_dir` is the version and `settings.model_created_at`
equals the card's `created_at` (otherwise skipped with a notice). Never touches the model file or
`model_card.json`; on failure removes only `report/`.
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path
from typing import Any

from recsys.common import REPO_ROOT, fail, read_json
from recsys.s4_evaluation.evaluate import RESULTS_STEM

REPORT_DIR = "report"
MAX_REPORT_FILE_MB = 1.0
MAX_REPORT_MB = 5.0
# Same pattern as the service's admin API (`GET /admin/models/{version}`).
_VERSION = re.compile(r"v[0-9]+-[a-z0-9]+(-[a-z0-9]+)*")
_BUNDLE_NAME = re.compile(r"[a-z0-9_]+\.(png|json|md)")

# (source path, bundle file name)
BundleFile = tuple[Path, str]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True, help="exported version folder, e.g. v1-sim-20261110-xgbrank")
    parser.add_argument("--reports-dir", type=Path, default=Path("reports"))
    parser.add_argument("--hybrid-dir", type=Path, default=Path("reports/hybrid"))
    parser.add_argument("--export-dir", type=Path, default=REPO_ROOT / "recommendation-service" / "models" / "preference")
    return parser


def preference_files(reports_dir: Path) -> list[BundleFile]:
    """The `make evaluate` report files that exist (results JSON / MD + flattened figures)."""
    files = [
        (reports_dir / f"{RESULTS_STEM}.{ext}", f"{RESULTS_STEM}.{ext}")
        for ext in ("json", "md")
    ]
    files += [(path, path.name) for path in sorted((reports_dir / "figures").glob("*.png"))]
    return [(path, name) for path, name in files if path.is_file()]


def hybrid_files(hybrid_dir: Path) -> list[BundleFile]:
    """The `make experiment-hybrid` report files that exist, renamed with a `hybrid_` prefix."""
    files = [(hybrid_dir / "results.json", "hybrid_results.json"), (hybrid_dir / "SUMMARY.md", "hybrid_summary.md")]
    files += [(path, f"hybrid_{path.name}") for path in sorted((hybrid_dir / "figures").glob("*.png"))]
    return [(path, name) for path, name in files if path.is_file()]


def write_bundle(files: list[BundleFile], report_dir: Path) -> None:
    """Check the bundle guards, then (re)write `report_dir` with exactly `files`. Fails before
    writing anything when a guard is broken; removes `report_dir` when the copy itself fails."""
    total_mb = 0.0
    for path, name in files:
        if not _BUNDLE_NAME.fullmatch(name):
            fail(f"{path}: bundle name {name!r} must be lowercase [a-z0-9_] + .png / .json / .md")
        size_mb = path.stat().st_size / 1024**2
        if size_mb > MAX_REPORT_FILE_MB:
            fail(f"{path} is {size_mb:.2f} MB, limit {MAX_REPORT_FILE_MB:g} MB per report file")
        total_mb += size_mb
    if total_mb > MAX_REPORT_MB:
        fail(f"report bundle is {total_mb:.2f} MB, limit {MAX_REPORT_MB:g} MB")
    shutil.rmtree(report_dir, ignore_errors=True)
    try:
        report_dir.mkdir(parents=True)
        for path, name in files:
            shutil.copyfile(path, report_dir / name)
    except BaseException:
        shutil.rmtree(report_dir, ignore_errors=True)
        raise


def _hybrid_matches(results: dict[str, Any] | None, version: str, card: dict[str, Any]) -> bool:
    settings = results.get("settings") if isinstance(results, dict) else None
    if not isinstance(settings, dict):
        return False
    model_dir = settings.get("model_dir")
    if not isinstance(model_dir, str) or not model_dir:
        return False
    created_at = settings.get("model_created_at")
    return Path(model_dir).name == version and created_at is not None and created_at == card.get("created_at")


def main() -> None:
    args = build_parser().parse_args()
    version = args.version
    if not _VERSION.fullmatch(version):
        fail(f"VERSION {version!r} must look like v<N>-<data>-<YYYYMMDD>-<algo> (lowercase)")
    target = args.export_dir / version
    card = read_json(target / "model_card.json")
    if card is None:
        fail(f"{target / 'model_card.json'} not found - run `make export` first")

    results_path = args.reports_dir / f"{RESULTS_STEM}.json"
    results = read_json(results_path)
    if results is None:
        fail(f"{results_path} not found - run `make evaluate` first")
    all_users = results.get("all_users")
    best = results.get("best")
    metrics = card.get("metrics")
    card_test = metrics.get("test") if isinstance(metrics, dict) else None
    if not isinstance(all_users, dict) or not isinstance(best, str) or best not in all_users:
        fail(f"{results_path} has no all_users[best] - re-run `make evaluate`")
    if not isinstance(card_test, dict) or not card_test:
        fail(f"{target / 'model_card.json'} has no metrics.test")
    if all_users[best] != card_test:
        fail(f"{results_path} is stale (all_users[{best!r}] != metrics.test of {version}) - re-run `make evaluate`")
    files = preference_files(args.reports_dir)

    if _hybrid_matches(read_json(args.hybrid_dir / "results.json"), version, card):
        files += hybrid_files(args.hybrid_dir)
    else:
        print(f"notice: {args.hybrid_dir / 'results.json'} is missing or belongs to another model - hybrid files skipped")

    write_bundle(files, target / REPORT_DIR)
    print(f"Copied {len(files)} report files to {target / REPORT_DIR}.")


if __name__ == "__main__":
    main()
