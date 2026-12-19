"""Chọn trọng số `RANK_LIKE` (giống kính đã thích) trên val, rồi đo một lần trên test.

    python -m recsys.experiments.experiment_like_weight --version v3-bal-20261218-xgb \
        --catalog-json <catalog.json> --out reports/balanced/like_weight.json

Quy tắc chọn: reports/calibrated/COMPARISON.md mục 8a. LIKE mô phỏng trước thời điểm dự đoán đóng vai danh
sách yêu thích. Đặc trưng hồ sơ được tính lại bằng `app.ml.features` với `decay_likes=False`; bản
`decay_likes=True` phải trùng dataset gốc (kiểm tra trước khi dùng).
"""
from __future__ import annotations

import argparse
import json
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.ml import features as F
from app.ml.hybrid import rank_normalize
from app.ml.like_similarity import nearest_liked, similarity, to_like_item, wishlist_ids
from app.schemas.recommend import CatalogProductDto
from recsys.common import read_interactions, write_json
from recsys.experiments.compare_versions import model_scores
from recsys.s3_training import metrics
from recsys.s3_training.train import load_split

GRID = (0.0, 0.1, 0.2, 0.3, 0.4, 0.5)


def load_catalog_json(path: Path):
    dtos = [CatalogProductDto.model_validate(p) for p in json.loads(path.read_text(encoding="utf-8"))]
    products = {
        d.id: F.Product(d.id, d.brand.name, d.frameShape.value, d.materialType, d.genderTarget.value,
                        float(d.basePrice), tuple(sorted({v.color for v in d.variants if v.color})))
        for d in dtos
    }
    return products, {d.id: to_like_item(d) for d in dtos}


def prepare(job: tuple[str, str, str, Path]) -> dict:
    """Per-row scores of one split: model score with/without like decay, and likeSim."""
    dataset, split, version, catalog_json = job
    catalog, items = load_catalog_json(catalog_json)
    folder = Path("data") / dataset
    frame = load_split(folder / "dataset", split).reset_index(drop=True)
    log = read_interactions(folder / "interactions.parquet")
    users = set(frame["user_id"])
    events = defaultdict(list)
    for u, p, t, ts in zip(log["user_id"], log["product_id"], log["event_type"], log["occurred_at"]):
        if u in users and p in catalog:
            events[u].append(F.Event(u, p, t, ts.to_pydatetime()))
    times = {u: [e.occurred_at for e in evs] for u, evs in events.items()}
    names = F.feature_names()
    user_cols, cross_cols = names[: names.index("p_shape_" + F.FRAME_SHAPES[0])], names[names.index("x_cos_shape"):]
    cols = user_cols + cross_cols
    pairs: dict[tuple[str, str], float] = {}
    for a in items:
        for b in items:
            pairs[a, b] = similarity(items[a], items[b]) if a != b else 0.0
    fresh = {flag: frame[cols].to_numpy(dtype=np.float64).copy() for flag in (True, False)}
    like, has_like = np.zeros(len(frame)), np.zeros(len(frame), dtype=bool)
    wishlists: dict[int, list[str]] = {}  # first row of the group -> liked products, oldest first
    zero_features = F.build_product_features(next(iter(catalog.values())), (0.0, 0, 0, None), [0, 1, 2], log["occurred_at"].iloc[0].to_pydatetime())
    ui = [names.index(c) for c in cols]
    products = frame["product_id"].to_numpy()
    for n, (_, rows) in enumerate(frame.groupby("group_id", sort=False).indices.items()):
        user, ts = frame["user_id"].iat[rows[0]], frame["ts"].iat[rows[0]].to_pydatetime()
        history = events[user][: bisect_left(times[user], ts)]
        liked = [p for p in wishlist_ids(history) if p in items]
        if not liked:
            continue
        has_like[rows] = True
        wishlists[int(rows[0])] = liked
        for i in rows:
            like[i] = max(pairs[products[i], q] for q in liked)
        for flag in ((True, False) if n % 25 == 0 else (False,)):  # 4% of the groups check parity
            profile = F.build_user_profile(history, catalog, ts, decay_likes=flag)
            for i in rows:
                vector, _ = F.vectorize(profile, zero_features, F.build_cross_features(profile, catalog[products[i]]))
                fresh[flag][i] = vector[ui]
    original = frame[cols].to_numpy(dtype=np.float64)
    drift = float(np.max(np.abs(fresh[True] - original) / (1 + np.abs(original))))
    assert drift < 1e-4, f"profile features differ from the dataset: {drift}"
    check = products[has_like][0]
    assert nearest_liked(check, [check], items) == (0.0, None)
    base = model_scores(version, frame)
    frame[cols] = fresh[False].astype(np.float32)
    return {
        "g": frame["group_id"].to_numpy(), "y": frame["label"].to_numpy(), "p": products,
        "base": base, "standing": model_scores(version, frame), "like": like, "has_like": has_like,
        "wishlists": wishlists,
    }


def final_scores(d: dict, w: float, standing: bool = True) -> np.ndarray:
    """Serving's formula without a face: w = 0 keeps the current behaviour."""
    out = np.empty(len(d["g"]))
    pref = d["standing"] if standing and (w > 0) else d["base"]
    starts = np.flatnonzero(np.r_[True, d["g"][1:] != d["g"][:-1]])
    for a, b in zip(starts, np.r_[starts[1:], len(out)]):
        out[a:b] = rank_normalize(pref[a:b])
        if w > 0 and d["has_like"][a]:
            out[a:b] = (1 - w) * out[a:b] + w * rank_normalize(d["like"][a:b])
    return out


def evaluate(d: dict, mask: np.ndarray, score: np.ndarray):
    return metrics.per_user_metrics(d["g"][mask], d["y"][mask], score[mask], d["p"][mask])


def summary(d: dict, mask: np.ndarray) -> dict:
    per = {f"w={w}": evaluate(d, mask, final_scores(d, w)) for w in GRID}
    score = np.empty(len(d["g"]))
    starts = np.flatnonzero(np.r_[True, d["g"][1:] != d["g"][:-1]])
    for a, b in zip(starts, np.r_[starts[1:], len(score)]):
        score[a:b] = rank_normalize(d["standing"][a:b])
    per["standing_only"] = evaluate(d, mask, score)
    base = per["w=0.0"]["ndcg@10"].to_numpy()
    return {"n_users": int(len(np.unique(d["g"][mask]))), "models": {
        name: {m: metrics.bootstrap_ci(table, 1000, 42)[m] for m in ("ndcg@10", "hitrate@10")}
        | {"minus_w0": metrics.paired_bootstrap(table["ndcg@10"].to_numpy(), base, 1000, 42)}
        for name, table in per.items()
    }}, per


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--catalog-json", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    jobs = {"val": ("sim_balanced", "val"), "test_v3": ("sim_balanced", "eval_candidates"), "test_v2": ("sim_calibrated", "eval_candidates")}
    with ProcessPoolExecutor(3) as pool:
        data = dict(zip(jobs, pool.map(prepare, [(*job, args.version, args.catalog_json) for job in jobs.values()])))

    val, per = summary(data["val"], data["val"]["has_like"])
    best = max(GRID, key=lambda w: val["models"][f"w={w}"]["ndcg@10"]["mean"])
    target = per[f"w={best}"]["ndcg@10"].to_numpy()
    versus_best = {w: metrics.paired_bootstrap(per[f"w={w}"]["ndcg@10"].to_numpy(), target, 1000, 42) for w in GRID}
    chosen = max(w for w in GRID if w == best or versus_best[w]["ci_high"] >= 0)
    result = {"w_val": best, "w_live": chosen, "val": val, "val_minus_best": {str(w): v for w, v in versus_best.items()}}
    for name in ("test_v3", "test_v2"):
        d = data[name]
        result[name] = {"all_users": summary(d, np.ones(len(d["g"]), bool))[0], "users_with_likes": summary(d, d["has_like"])[0]}
    write_json(result, args.out)
    print("w_val", best, "w_live", chosen)
    for name, part in (("val", val), *((f"{t}/{k}", result[t][k]) for t in ("test_v3", "test_v2") for k in result[t])):
        print(name, part["n_users"])
        for model, v in part["models"].items():
            n, m = v["ndcg@10"], v["minus_w0"]
            print(f"  {model:14} {n['mean']:.4f} [{n['ci_low']:.4f};{n['ci_high']:.4f}] hit {v['hitrate@10']['mean']:.4f}  Δ {m['delta']:+.4f} [{m['ci_low']:+.4f};{m['ci_high']:+.4f}]")


if __name__ == "__main__":
    main()
