"""Thí nghiệm phụ: chạy cách làm của AI 2 (XGBoost rank:ndcg) trên dữ liệu hành vi THẬT công khai.

Dữ liệu: Taobao UserBehavior (Zhu và cs., KDD 2018) và Tmall Repeat Buyers (cuộc thi IJCAI-15),
đã cắt bằng `recsys.s1_sources.sample_taobao` / `sample_tmall` vào data/taobao, data/tmall
(cùng schema với data/sim/interactions.parquet).

Giữ nguyên giao thức của pipeline chính (build_dataset + train + evaluate):
- Nhãn: một dòng positive cho mỗi (user, sản phẩm), ts = sự kiện đầu tiên, nhãn = max
  (VIEW 1, LIKE 2, ADD_TO_CART 3, PURCHASE 4) - giống app.ml.features.EVENT_LABELS.
- Chia leave-last-out theo thời gian: người có >= 3 sản phẩm -> cuối = test, kế cuối = val.
- Mẫu âm: sản phẩm người đó chưa từng chạm; train/val 20 (10 đều + 10 theo độ phổ biến).
- Đặc trưng chỉ lấy từ sự kiện TRƯỚC ts (không rò rỉ), trọng số sự kiện và suy giảm TAU = 14
  ngày giống app.ml.features.
- XGBRanker rank:ndcg, lưới {n_estimators 100/300} x {max_depth 4/6}, learning_rate 0.05,
  subsample/colsample 0.8 (giống train.py), chọn theo NDCG@10 trên val.
- So với baseline Popularity (p_log_pop) và "Content" (x_cat_affinity: tỉ trọng sở thích danh mục).

Khác pipeline chính (vì dữ liệu khác):
- Không có dáng gọng / chất liệu / màu / giá -> thay bằng danh mục (và thương hiệu với Tmall):
  ~25 đặc trưng thay vì 63. Cùng ý nghĩa: hồ sơ user (đếm hành vi theo cửa sổ 7/30/all ngày),
  sản phẩm (độ phổ biến suy giảm, tỉ lệ mua, tuổi), chéo (sở thích danh mục/thương hiệu).
- Catalog hàng trăm nghìn sản phẩm nên test KHÔNG xếp hạng toàn bộ catalog mà dùng 1 positive +
  100 mẫu âm (50 đều + 50 phổ biến) - "sampled metric", số tuyệt đối không so trực tiếp với
  preference_results.md (60 sản phẩm, full ranking). Chỉ so tương đối mô hình vs baseline.
- Mẫu âm theo độ phổ biến dùng số sự kiện của sản phẩm trên cả log (chỉ ảnh hưởng cách chọn mẫu
  âm, không vào đặc trưng).
- Train giới hạn tối đa --max-train-groups nhóm (lấy ngẫu nhiên, seed) cho vừa CPU.

Chạy (từ ml/recommendation/):
    python -m recsys.experiments.experiment_public_datasets --data-dir data/taobao --name taobao
    python -m recsys.experiments.experiment_public_datasets --data-dir data/tmall --name tmall
Kết quả: reports/public_datasets/<name>_results.md + .json
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

LABELS = {"VIEW": 1, "LIKE": 2, "ADD_TO_CART": 3, "PURCHASE": 4}
WEIGHTS = {"VIEW": 1.0, "LIKE": 3.0, "ADD_TO_CART": 4.0, "PURCHASE": 5.0}
TYPES = ("VIEW", "LIKE", "ADD_TO_CART", "PURCHASE")
WINDOWS = (("7d", 7.0), ("30d", 30.0), ("all", None))
TAU = 14.0
N_NEG_TRAIN = 20
N_NEG_TEST = 100
GRID = [{"n_estimators": n, "max_depth": d} for n in (100, 300) for d in (4, 6)]
XGB_FIXED = {"learning_rate": 0.05, "subsample": 0.8, "colsample_bytree": 0.8, "tree_method": "hist"}
KS = (5, 10)
N_BOOT = 1000


def load(data_dir: Path):
    ev = pd.read_parquet(data_dir / "interactions.parquet", columns=["user_id", "product_id", "event_type", "occurred_at"])
    ev = ev[ev["event_type"].isin(LABELS)].reset_index(drop=True)
    items = pd.read_csv(data_dir / "items.csv", dtype=str)
    cat = items.set_index("product_id")["category_id" if "category_id" in items else "cat_id"]
    ev["cat"] = ev["product_id"].map(cat).fillna("?")
    if "brand_id" in items:
        ev["brand"] = ev["product_id"].map(items.set_index("product_id")["brand_id"]).fillna("?")
    t0 = ev["occurred_at"].min()
    ev["t"] = (ev["occurred_at"] - t0).dt.total_seconds() / 86400.0
    ev["w"] = ev["event_type"].map(WEIGHTS)
    ev["ew"] = ev["w"] * np.exp(ev["t"] / TAU)  # decayed sum trick: pop(t) = exp(-t/TAU) * sum(w*exp(t_e/TAU))
    return ev.sort_values("t", kind="stable").reset_index(drop=True)


def make_groups(ev: pd.DataFrame, rng, max_train: int) -> pd.DataFrame:
    ev = ev.assign(label=ev["event_type"].map(LABELS))
    pos = ev.groupby(["user_id", "product_id"], sort=False).agg(ts=("t", "min"), label=("label", "max")).reset_index()
    pos = pos.sort_values(["user_id", "ts", "product_id"], kind="stable")
    rank = pos.groupby("user_id").cumcount()
    n = pos.groupby("user_id")["product_id"].transform("size")
    pos["split"] = np.where((n >= 3) & (rank == n - 1), "test", np.where((n >= 3) & (rank == n - 2), "val", "train"))
    train = pos[pos["split"] == "train"]
    if len(train) > max_train:
        keep = rng.choice(len(train), size=max_train, replace=False)
        pos = pd.concat([train.iloc[np.sort(keep)], pos[pos["split"] != "train"]])
    pos = pos.reset_index(drop=True)
    pos["group_id"] = np.arange(len(pos))
    return pos


def add_negatives(pos: pd.DataFrame, ev: pd.DataFrame, rng) -> pd.DataFrame:
    touched = ev.groupby("user_id")["product_id"].agg(set).to_dict()
    counts = ev["product_id"].value_counts()
    universe = counts.index.to_numpy()
    pop_p = (counts.to_numpy() / counts.sum()).astype(np.float64)
    users, items, gids, labels, ts, splits = [], [], [], [], [], []
    for row in pos.itertuples(index=False):
        k = N_NEG_TEST if row.split == "test" else N_NEG_TRAIN
        seen = touched[row.user_id]
        chosen: list[str] = []
        for draw in (lambda m: rng.integers(0, len(universe), m), lambda m: rng.choice(len(universe), m, p=pop_p)):
            need = k // 2
            while need > 0:
                for j in draw(need * 3):
                    p = universe[j]
                    if p not in seen and p not in chosen:
                        chosen.append(p)
                        need -= 1
                        if need == 0:
                            break
        n = len(chosen) + 1
        users += [row.user_id] * n
        items += [row.product_id] + chosen
        gids += [row.group_id] * n
        labels += [row.label] + [0] * len(chosen)
        ts += [row.ts] * n
        splits += [row.split] * n
    return pd.DataFrame({"user_id": users, "product_id": items, "group_id": gids, "label": labels, "t": ts, "split": splits})


def asof(q: pd.DataFrame, table: pd.DataFrame, by: list[str], cols: list[str], at: str = "t") -> pd.DataFrame:
    """Values of `cols` from the last row of `table` (same `by`) strictly before q[at]; NaN if none."""
    left = q[by + [at]].copy()
    left["_row"] = np.arange(len(q))
    left = left.rename(columns={at: "t"}).sort_values("t", kind="stable")
    right = table[by + ["t"] + cols].sort_values("t", kind="stable")
    out = pd.merge_asof(left, right, on="t", by=by, allow_exact_matches=False, direction="backward")
    return out.sort_values("_row")[cols].reset_index(drop=True)


def cumulative(ev: pd.DataFrame, by: list[str], value_cols: dict[str, pd.Series]) -> pd.DataFrame:
    table = ev[by + ["t"]].copy()
    for name, values in value_cols.items():
        table[name] = values.groupby([ev[c] for c in by]).cumsum().to_numpy()
    return table


def features(rows: pd.DataFrame, ev: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    q = rows.merge(ev.drop_duplicates("product_id")[["product_id", "cat"] + (["brand"] if "brand" in ev else [])], on="product_id", how="left")
    t = q["t"].to_numpy()
    feats: dict[str, np.ndarray] = {}

    # user: counts per type x window, recency, #products
    onehots = {f"c_{ty}": (ev["event_type"] == ty).astype(np.float64) for ty in TYPES}
    first_touch = (~ev.duplicated(["user_id", "product_id"])).astype(np.float64)
    ut = cumulative(ev, ["user_id"], {**onehots, "n_prod": first_touch, "S": ev["ew"]})
    ut["last_t"] = ev["t"].to_numpy()
    now = asof(q, ut, ["user_id"], list(onehots) + ["n_prod", "S", "last_t"]).fillna(0.0)
    has = asof(q, ut, ["user_id"], ["last_t"])["last_t"].notna().to_numpy()
    for wname, w in WINDOWS:
        if w is None:
            before = now
        else:
            qw = q.assign(tw=q["t"] - w)
            before_w = asof(qw, ut, ["user_id"], list(onehots), at="tw").fillna(0.0)
            before = now[list(onehots)] - before_w
        for ty in TYPES:
            feats[f"u_cnt_{ty}_{wname}"] = before[f"c_{ty}"].to_numpy()
    feats["u_days_since_last"] = np.where(has, t - now["last_t"].to_numpy(), -1.0)
    feats["u_n_products"] = now["n_prod"].to_numpy()
    feats["u_has_history"] = has.astype(np.float64)
    user_S = now["S"].to_numpy()

    # product: decayed popularity, purchase rate, age
    pt = cumulative(ev, ["product_id"], {"S": ev["ew"], "nv": onehots["c_VIEW"], "np": onehots["c_PURCHASE"]})
    pt["first_t"] = ev.groupby("product_id")["t"].transform("min").to_numpy()
    pv = asof(q, pt, ["product_id"], ["S", "nv", "np", "first_t"])
    feats["p_log_pop"] = np.log1p(np.exp(-t / TAU) * pv["S"].fillna(0.0).to_numpy())
    nv = pv["nv"].fillna(0.0).to_numpy()
    feats["p_purchase_rate"] = np.where(nv > 0, np.minimum(1.0, pv["np"].fillna(0.0).to_numpy() / np.maximum(nv, 1)), 0.0)
    feats["p_age_days"] = np.where(pv["first_t"].notna(), np.maximum(0.0, t - pv["first_t"].fillna(0.0).to_numpy()), 0.0)

    # category (and brand): popularity + user affinity (share of the user's decayed weight)
    groups = [("cat", "cat")] + ([("brand", "brand")] if "brand" in ev else [])
    for key, name in groups:
        ct = cumulative(ev, [key], {"S": ev["ew"]})
        feats[f"p_{name}_log_pop"] = np.log1p(np.exp(-t / TAU) * asof(q, ct, [key], ["S"])["S"].fillna(0.0).to_numpy())
        uct = cumulative(ev, ["user_id", key], {"S": ev["ew"], "n": pd.Series(1.0, index=ev.index)})
        uc = asof(q, uct, ["user_id", key], ["S", "n"]).fillna(0.0)
        feats[f"x_{name}_affinity"] = np.where(user_S > 0, uc["S"].to_numpy() / np.where(user_S > 0, user_S, 1.0), 0.0)
        feats[f"x_{name}_events"] = uc["n"].to_numpy()

    names = list(feats)
    return np.column_stack([feats[n] for n in names]).astype(np.float32), names


def per_group(frame: pd.DataFrame, scores: np.ndarray, ks=KS) -> pd.DataFrame:
    f = frame[["group_id", "label", "product_id"]].copy()
    f["score"] = scores
    f = f.sort_values(["group_id", "score", "product_id"], ascending=[True, False, True], kind="mergesort")
    f["rank"] = f.groupby("group_id").cumcount() + 1
    p = f[f["label"] > 0].set_index("group_id")
    out = pd.DataFrame(index=p.index)
    out["label"] = p["label"]
    for k in ks:
        out[f"hitrate@{k}"] = (p["rank"] <= k).astype(float)
        out[f"ndcg@{k}"] = np.where(p["rank"] <= k, 1.0 / np.log2(p["rank"] + 1.0), 0.0)  # |R_u|=1: graded gain cancels
    return out


def boot_ci(values: np.ndarray, rng) -> tuple[float, float]:
    idx = rng.integers(0, len(values), (N_BOOT, len(values)))
    means = values[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def paired_p(a: np.ndarray, b: np.ndarray, rng) -> float:
    """One-sided bootstrap p-value of mean(a - b) <= 0."""
    d = a - b
    idx = rng.integers(0, len(d), (N_BOOT, len(d)))
    return float((d[idx].mean(axis=1) <= 0).mean())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out-dir", type=Path, default=Path("reports/public_datasets"))
    ap.add_argument("--max-train-groups", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    from xgboost import XGBRanker

    started = time.monotonic()
    rng = np.random.default_rng(args.seed)
    ev = load(args.data_dir)
    pos = make_groups(ev, rng, args.max_train_groups)
    rows = add_negatives(pos, ev, rng)
    X, names = features(rows, ev)
    print(f"[{time.monotonic() - started:.0f}s] {len(ev):,} sự kiện, {len(pos):,} nhóm, {len(rows):,} dòng, {len(names)} đặc trưng", flush=True)

    split = rows["split"].to_numpy()
    data = {s: (rows[split == s].reset_index(drop=True), X[split == s]) for s in ("train", "val", "test")}
    tr, Xtr = data["train"]
    va, Xva = data["val"]
    te, Xte = data["test"]
    col = {n: i for i, n in enumerate(names)}

    val_results = []
    best = None
    for params in GRID:
        model = XGBRanker(objective="rank:ndcg", random_state=args.seed, n_jobs=-1, **XGB_FIXED, **params)
        model.fit(Xtr, tr["label"].to_numpy(), qid=tr["group_id"].to_numpy())
        v = per_group(va, model.predict(Xva, output_margin=True))["ndcg@10"].mean()
        val_results.append({**params, "val_ndcg@10": round(float(v), 4)})
        print(f"[{time.monotonic() - started:.0f}s] {params} val NDCG@10={v:.4f}", flush=True)
        if best is None or v > best[0]:
            best = (v, params, model)
    _, best_params, model = best

    scorers = {
        "Popularity": Xte[:, col["p_log_pop"]].astype(np.float64),
        "Content (danh mục)": Xte[:, col["x_cat_affinity"]].astype(np.float64),
        "XGBoost ranker": model.predict(Xte, output_margin=True),
    }
    val_base = {
        "Popularity": per_group(va, Xva[:, col["p_log_pop"]])["ndcg@10"].mean(),
        "Content (danh mục)": per_group(va, Xva[:, col["x_cat_affinity"]])["ndcg@10"].mean(),
    }
    test = {name: per_group(te, s) for name, s in scorers.items()}
    boot = np.random.default_rng(args.seed)
    results = {}
    for subset, mask_fn in (("all", lambda g: np.ones(len(g), bool)), ("label>=2", lambda g: g["label"].to_numpy() >= 2)):
        results[subset] = {}
        for name, g in test.items():
            g = g[mask_fn(g)]
            results[subset][name] = {"n_users": int(len(g))}
            for m in [f"{k}@{n}" for n in KS for k in ("hitrate", "ndcg")]:
                vals = g[m].to_numpy()
                results[subset][name][m] = (float(vals.mean()), *boot_ci(vals, boot))
    xg, popg = test["XGBoost ranker"], test["Popularity"]
    p_value = paired_p(xg["ndcg@10"].to_numpy(), popg["ndcg@10"].to_numpy(), boot)
    gain = model.get_booster().get_score(importance_type="gain")
    top = sorted(((names[int(k[1:])], v) for k, v in gain.items()), key=lambda x: -x[1])[:10]

    meta = {
        "dataset": args.name, "n_events": int(len(ev)), "n_users": int(ev["user_id"].nunique()),
        "n_products": int(ev["product_id"].nunique()),
        "n_groups": {s: int((pos["split"] == s).sum()) for s in ("train", "val", "test")},
        "label_counts_test": {int(k): int(v) for k, v in pos[pos["split"] == "test"]["label"].value_counts().sort_index().items()},
        "features": names, "best_params": {**XGB_FIXED, **best_params}, "val": val_results,
        "val_baselines_ndcg@10": {k: round(float(v), 4) for k, v in val_base.items()},
        "test": results, "p_value_xgb_gt_pop_ndcg@10": p_value, "top_features_gain": top,
        "seed": args.seed, "runtime_s": round(time.monotonic() - started, 1),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / f"{args.name}_results.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    def fmt(v):
        return f"{v[0]:.4f} [{v[1]:.4f}, {v[2]:.4f}]"
    lines = [
        f"# AI 2 trên dữ liệu thật: {args.name}",
        "",
        f"Sinh bởi `recsys.experiments.experiment_public_datasets` (seed {args.seed}, {meta['runtime_s']:.0f}s CPU).",
        f"Dữ liệu: {meta['n_users']:,} người, {meta['n_products']:,} sản phẩm, {meta['n_events']:,} sự kiện; "
        f"nhóm train/val/test = {meta['n_groups']['train']:,} / {meta['n_groups']['val']:,} / {meta['n_groups']['test']:,}.",
        f"{len(names)} đặc trưng (không có dáng gọng/chất liệu/giá vì dữ liệu không có).",
        "",
        "**Giao thức test:** mỗi người 1 sản phẩm giữ lại (cuối cùng theo thời gian) + 100 mẫu âm chưa chạm "
        "(50 đều + 50 theo độ phổ biến). Đây là sampled metric: chỉ so mô hình với baseline, không so số tuyệt đối "
        "với preference_results.md (60 sản phẩm, xếp hạng toàn bộ). CI 95% = bootstrap 1000 lần theo người.",
        "",
        f"Mô hình chọn trên val: XGBoost ranker {best_params} (lưới giống train.py).",
        "",
    ]
    for subset, title in (("all", "Test - tất cả người dùng"), ("label>=2", "Test - người có sản phẩm giữ lại là thích/giỏ/mua (nhãn >= 2)")):
        lines += [f"## {title}", "", "| mô hình | HitRate@5 | NDCG@5 | HitRate@10 | NDCG@10 | số người |", "|---|---|---|---|---|---|"]
        for name, r in results[subset].items():
            lines.append(f"| {name} | {fmt(r['hitrate@5'])} | {fmt(r['ndcg@5'])} | {fmt(r['hitrate@10'])} | {fmt(r['ndcg@10'])} | {r['n_users']:,} |")
        lines.append("")
    lift = results["all"]["XGBoost ranker"]["ndcg@10"][0] / results["all"]["Popularity"]["ndcg@10"][0] - 1
    lines += [
        f"**XGBoost ranker vs Popularity (NDCG@10, tất cả):** {lift:+.1%}, p (bootstrap cặp, một phía) = {p_value:.3f}.",
        "",
        "## Val NDCG@10 (sampled 1:20, chỉ để chọn mô hình)",
        "",
        "| cấu hình | val NDCG@10 |", "|---|---|",
        *[f"| Popularity | {val_base['Popularity']:.4f} |", f"| Content (danh mục) | {val_base['Content (danh mục)']:.4f} |"],
        *[f"| XGBoost ranker n_estimators={r['n_estimators']}, max_depth={r['max_depth']} | {r['val_ndcg@10']:.4f} |" for r in val_results],
        "",
        "## 10 đặc trưng quan trọng nhất (gain)",
        "",
        *[f"{i + 1}. `{n}` ({v:.1f})" for i, (n, v) in enumerate(top)],
        "",
    ]
    (args.out_dir / f"{args.name}_results.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
