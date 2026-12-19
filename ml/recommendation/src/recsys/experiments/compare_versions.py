"""So sánh công bằng các phiên bản model đã export trên CÙNG một tập test (eval_candidates).

    python -m recsys.experiments.compare_versions --dataset-dir data/sim_calibrated/dataset \
        --old v1-sim-20261110-xgbrank --new <version> --out reports/calibrated/version_comparison.json

Hai phần: toàn bộ catalog, và chỉ các sản phẩm trong seed gốc (người dùng có sản phẩm giữ lại thuộc seed
gốc, ứng viên cũng chỉ lấy seed gốc). `p_price_band` được tính lại theo `price_band_edges` trong card của
từng model, giống lúc phục vụ. Không huấn luyện hay chọn gì ở đây.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from app.ml import features, preference
from recsys.common import REPO_ROOT, SEED_PRODUCTS_JSON, read_json, write_json
from recsys.s1_sources.catalog import load_catalog
from recsys.s3_training import baselines, metrics
from recsys.s3_training.train import feature_matrix, load_split

MODELS = REPO_ROOT / "recommendation-service" / "models" / "preference"


def model_scores(version: str, frame: pd.DataFrame) -> np.ndarray:
    import xgboost

    card = read_json(MODELS / version / "model_card.json")
    assert card["feature_names"] == features.feature_names()
    X = feature_matrix(frame).copy()
    names = features.feature_names()
    X[:, names.index("p_price_band")] = np.searchsorted(
        np.asarray(card["price_band_edges"]), frame["p_price"].to_numpy(dtype=np.float64), side="right"
    )
    booster = xgboost.Booster(model_file=str(MODELS / version / "model.json"))
    return preference.raw_score(booster, card["calibration"]["raw_score"], X)


def table(frame: pd.DataFrame, old: list[str], new: str) -> dict:
    g, y, p = (frame[c].to_numpy() for c in ("group_id", "label", "product_id"))
    scores = {name: fn(frame) for name, fn in baselines.BASELINES.items()}
    scores |= {version: model_scores(version, frame) for version in [*old, new]}
    scores["random"] = np.random.default_rng(42).random(len(frame))
    per_user = {name: metrics.per_user_metrics(g, y, s, p) for name, s in scores.items()}
    out = {"n_users": int(frame["group_id"].nunique()), "candidates_per_user": len(frame) / frame["group_id"].nunique(), "models": {}}
    for name, pu in per_user.items():
        ci = metrics.bootstrap_ci(pu, 1000, 42)
        out["models"][name] = {m: ci[m] for m in ("ndcg@10", "hitrate@10", "ndcg@5", "hitrate@5")}
    for other in (*old, "popularity"):
        a, b = (per_user[n]["ndcg@10"].to_numpy() for n in (new, other))
        out[f"paired_ndcg@10_new_minus_{other}"] = metrics.paired_bootstrap(a, b, 1000, 42)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--old", nargs="+", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--catalog-url", default="http://localhost:8088/api/products")
    parser.add_argument("--catalog-pickle", type=Path, help="catalog đã lưu, dùng thay cho API")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    frame = load_split(args.dataset_dir, "eval_candidates")
    catalog = pd.read_pickle(args.catalog_pickle) if args.catalog_pickle else load_catalog("api", args.catalog_url)
    seed_skus = {x["sku"] for x in json.loads(SEED_PRODUCTS_JSON.read_text(encoding="utf-8"))["products"]}
    original = set(catalog.loc[catalog["sku"].isin(seed_skus), "product_id"])
    sub = frame[frame["product_id"].isin(original)]
    sub = sub[sub.groupby("group_id")["label"].transform("max") > 0]
    result = {"full_catalog": table(frame, args.old, args.new), "original_products_only": table(sub, args.old, args.new)}
    write_json(result, args.out)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
