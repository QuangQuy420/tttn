"""Đo việc dành `RANK_LIKE_SLOTS` ô đầu cho kính giống nhất với các kính vừa thích, trên tập test.

    python -m recsys.experiments.experiment_like_slots --version v3-bal-20261218-xgb \
        --catalog-json <catalog.json> --out reports/balanced/like_slots.json

Chỉ để báo cáo: số ô là lựa chọn của chủ dự án, không chọn bằng tập nào. Cùng cách xếp hạng với
`experiment_like_weight` (w = 0,3, toàn bộ kính, không giới hạn hãng/dáng, không dùng khuôn mặt).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from app.ml.like_similarity import similarity
from recsys.common import write_json
from recsys.experiments.experiment_like_weight import evaluate, final_scores, load_catalog_json, prepare
from recsys.s3_training import metrics

WEIGHT = 0.3
MIN_SIMILARITY = 0.65  # ranking_service.REASON_LIKE_SIMILARITY_MIN (that module needs FastAPI)


def with_slots(d: dict, score: np.ndarray, near_of: dict, slots: int) -> np.ndarray:
    """`score` with the picks of `ranking_service.like_slots` moved to the front of each group."""
    out = score.copy()
    starts = np.flatnonzero(np.r_[True, d["g"][1:] != d["g"][:-1]])
    for a, b in zip(starts, np.r_[starts[1:], len(out)]):
        liked = d["wishlists"].get(int(a), [])
        order = a + np.argsort(-score[a:b], kind="stable")
        taken = set(liked)
        for n, source in enumerate(reversed(liked[-slots:] if slots else [])):
            free = [i for i in order if d["p"][i] not in taken]
            if not free:
                break
            near = [near_of[d["p"][i], source] for i in free]
            best = int(np.argmax(near))
            if near[best] >= MIN_SIMILARITY:
                out[free[best]] = 10.0 - n
                taken.add(d["p"][free[best]])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--version", required=True)
    parser.add_argument("--catalog-json", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    jobs = {"test_v3": "sim_balanced", "test_v2": "sim_calibrated"}
    with ProcessPoolExecutor(2) as pool:
        data = dict(zip(jobs, pool.map(prepare, [(d, "eval_candidates", args.version, args.catalog_json) for d in jobs.values()])))
    items = load_catalog_json(args.catalog_json)[1]
    near_of = {(a, b): similarity(items[a], items[b]) for a in items for b in items}
    result = {}
    for name, d in data.items():
        score = final_scores(d, WEIGHT)
        for part, mask in (("all_users", np.ones(len(score), bool)), ("users_with_likes", d["has_like"])):
            per = {n: evaluate(d, mask, with_slots(d, score, near_of, n)) for n in (0, 1, 2, 3)}
            base = per[0]["ndcg@10"].to_numpy()
            result[f"{name}/{part}"] = {"n_users": int(len(np.unique(d["g"][mask])))} | {
                f"slots={n}": {m: metrics.bootstrap_ci(t, 1000, 42)[m] for m in ("ndcg@10", "hitrate@10")}
                | {"minus_slots0": metrics.paired_bootstrap(t["ndcg@10"].to_numpy(), base, 1000, 42)}
                for n, t in per.items()
            }
    write_json(result, args.out)
    for name, part in result.items():
        print(name, part["n_users"])
        for n in (0, 1, 2, 3):
            v = part[f"slots={n}"]
            a, m = v["ndcg@10"], v["minus_slots0"]
            print(f"  {n}: {a['mean']:.4f} [{a['ci_low']:.4f};{a['ci_high']:.4f}] hit {v['hitrate@10']['mean']:.4f} Δ {m['delta']:+.4f} [{m['ci_low']:+.4f};{m['ci_high']:+.4f}]")


if __name__ == "__main__":
    main()
