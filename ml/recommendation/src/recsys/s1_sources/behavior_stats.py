"""Đo thống kê hành vi của một log tương tác (Taobao / Tmall / mô phỏng) để hiệu chỉnh simulator.

    python -m recsys.s1_sources.behavior_stats taobao=data/taobao tmall=data/tmall sim=data/sim:60 --out reports/calibrated/behavior_stats.json

Mọi bộ dùng cùng định nghĩa. `events_per_user_*` không tính TRY_ON (log thật không có). `<x>_per_view` = số sự kiện x / số sự kiện VIEW.
Độ tập trung theo sản phẩm (lượt xem) được tính hai cách: trên toàn bộ sản phẩm có lượt xem (`*_all`,
KHÔNG so được giữa catalog 260 và 396.136 sản phẩm) và trên mẫu con `--sub` sản phẩm chọn ngẫu nhiên
(`*_sub`, trung bình 200 lần), vẫn chỉ là so sánh gần đúng.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from recsys.common import write_json

COLUMNS = ["user_id", "product_id", "event_type", "occurred_at"]
SESSION_GAP_MIN = 30
N_DRAWS = 200


def load(folder: Path) -> pd.DataFrame:
    """Đọc log, đổi id chuỗi sang số nguyên (groupby nhanh hơn)."""
    df = pd.read_parquet(folder / "interactions.parquet", columns=COLUMNS)
    for column in ("user_id", "product_id"):
        df[column] = pd.factorize(df[column])[0]
    return df


def gini(counts: np.ndarray) -> float:
    x = np.sort(counts.astype(float))
    n = len(x)
    return float((2 * np.arange(1, n + 1) - n - 1) @ x / (n * x.sum()))


def top_share(counts: np.ndarray, share: float) -> float:
    x = np.sort(counts)[::-1]
    return float(x[: max(1, round(len(x) * share))].sum() / x.sum())


def stats(df: pd.DataFrame, n_sub: int, catalog_size: int | None) -> dict[str, float]:
    df = df[df["event_type"] != "UNLIKE"]
    n = df["event_type"].value_counts()
    views, users = df[df["event_type"] == "VIEW"], df["user_id"].nunique()
    real_types = df[df["event_type"] != "TRY_ON"]  # log thật không có thử kính -> so trên cùng loại sự kiện
    per_user = real_types.groupby("user_id").size()
    days = (df["occurred_at"].max() - df["occurred_at"].min()).total_seconds() / 86400
    out: dict[str, float] = {
        "n_events": len(df), "n_events_no_tryon": len(real_types), "events_per_user_mean_with_tryon": len(df) / users,
        "n_users": users, "n_items": df["product_id"].nunique(), "days": days,
        "events_per_user_mean": per_user.mean(), "events_per_user_median": per_user.median(),
        "events_per_user_p90": per_user.quantile(0.9), "events_per_user_cv": per_user.std() / per_user.mean(),
        "events_per_user_day": per_user.mean() / days,
    }
    for name, event_type in (("tryon", "TRY_ON"), ("like", "LIKE"), ("cart", "ADD_TO_CART"), ("purchase", "PURCHASE")):
        out[f"{name}_per_view"] = n.get(event_type, 0) / n["VIEW"]
        out[f"users_with_{name}"] = df.loc[df["event_type"] == event_type, "user_id"].nunique() / users
    out["purchase_per_cart"] = n.get("PURCHASE", 0) / max(1, n.get("ADD_TO_CART", 0))
    purchases = df[df["event_type"] == "PURCHASE"].groupby("user_id").size()
    out["purchases_per_user_p99"] = purchases.reindex(per_user.index, fill_value=0).quantile(0.99)
    pairs = views.groupby(["user_id", "product_id"]).size()
    out["repeat_view_share"] = 1 - len(pairs) / len(views)  # phần lượt xem là xem lại
    out["pairs_viewed_2plus"] = float((pairs >= 2).mean())

    counts = views["product_id"].value_counts().to_numpy()
    if catalog_size:  # kể cả sản phẩm không có lượt xem
        counts = np.concatenate([counts, np.zeros(catalog_size - len(counts), dtype=int)])
    out |= {"gini_all": gini(counts), "top10_all": top_share(counts, 0.1), "top1_all": top_share(counts, 0.01)}
    rng = np.random.default_rng(42)
    draws = [counts[rng.choice(len(counts), size=min(n_sub, len(counts)), replace=False, shuffle=False)] for _ in range(N_DRAWS)]
    out["gini_sub"] = float(np.mean([gini(x) for x in draws]))
    out["top10_sub"] = float(np.mean([top_share(x, 0.1) for x in draws]))

    if (df["occurred_at"].dt.normalize() != df["occurred_at"]).any():  # Tmall chỉ có ngày, không có giờ
        s = df.sort_values(["user_id", "occurred_at"], kind="stable")
        gap = s.groupby("user_id")["occurred_at"].diff().dt.total_seconds()
        new = gap.isna() | (gap > SESSION_GAP_MIN * 60)
        size = s[s["event_type"] == "VIEW"].groupby(new.cumsum()).size()
        per_user_sessions = new.groupby(s["user_id"]).sum()
        out |= {
            "views_per_session_mean": size.mean(), "views_per_session_median": size.median(),
            "views_per_session_p90": size.quantile(0.9), "gap_in_session_s_median": gap[~new].median(),
            "gap_in_session_s_mean": gap[~new].mean(), "sessions_per_user_mean": per_user_sessions.mean(),
            "sessions_per_user_cv": per_user_sessions.std() / per_user_sessions.mean(),
        }
    return {key: round(float(value), 6) for key, value in out.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="+", help="tên=thư mục[:số sản phẩm trong catalog]")
    parser.add_argument("--sub", type=int, default=60, help="cỡ mẫu con sản phẩm khi đo độ tập trung")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = {}
    for item in args.sources:
        name, _, rest = item.partition("=")
        folder, _, size = rest.partition(":")
        result[name] = stats(load(Path(folder)), args.sub, int(size) if size else None)
    write_json(result, args.out)
    print(pd.DataFrame(result).round(4).to_string())


if __name__ == "__main__":
    main()
