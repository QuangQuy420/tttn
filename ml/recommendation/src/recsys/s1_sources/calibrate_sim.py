"""Hiệu chỉnh THAM SỐ của simulator (không đổi thuật toán) theo thống kê hành vi thật của Taobao.

    python -m recsys.s1_sources.calibrate_sim --stats reports/calibrated/behavior_before.json \
        --catalog-url http://localhost:8088/api/products --out configs/sim_calibrated.yaml

- Tính thẳng từ số đo: số phiên / lượt xem mỗi phiên (mean), độ lệch số sự kiện mỗi người, trần số lần mua (p99),
  khoảng cách giữa hai lượt xem.
- Tìm ngẫu nhiên có seed: nhiễu, nhiệt độ, tỉ lệ duyệt/trang chủ, trọng số phổ biến, k -> khớp tỉ lệ xem lại
  và độ tập trung sản phẩm. Loss KHÔNG dùng chất lượng mô hình gợi ý.
- `a` của phễu: cộng chênh lệch logit giữa tỉ lệ mục tiêu và tỉ lệ đo được sau mỗi lần chạy thử.
Ràng buộc của chuỗi VIEW -> TRY_ON -> LIKE -> ADD_TO_CART -> PURCHASE: LIKE >= ADD_TO_CART, trong khi Taobao có
LIKE (3,1% lượt xem) < ADD_TO_CART (6,3%). Ưu tiên khớp giỏ và mua; LIKE đặt ở mức thấp nhất chuỗi cho phép
(`CART_GIVEN_LIKE`). TRY_ON giữ tỉ lệ của mô phỏng cũ vì không có nguồn thật.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from recsys.common import fail, read_json, write_json
from recsys.s1_sources.behavior_stats import stats
from recsys.s1_sources.catalog import load_catalog
from recsys.s1_sources.simulate import Simulator

STEPS = ("try_on", "like", "add_to_cart", "purchase")
CART_GIVEN_LIKE = 0.9
# Điểm xuất phát của `a` (từ các lần chạy thử); vòng lặp logit bên dưới chỉnh tiếp tới khi khớp.
FUNNEL_START = {"try_on": -7.6, "like": -9.3, "add_to_cart": -6.1, "purchase": -9.8}
REFINED = 4  # số ứng viên tốt nhất được chạy thêm để phễu hội tụ
SEARCHED = ("repeat_view_share", "gini_sub", "top10_sub")


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return float(np.log(p / (1 - p)))


def measure(cfg: dict, catalog: pd.DataFrame, seed: int) -> dict[str, float]:
    start = datetime.fromisoformat(str(cfg["start_date"])).astimezone(timezone.utc)
    columns, _, _ = Simulator(cfg, catalog, np.random.default_rng(seed)).run(int(cfg["users"]), int(cfg["days"]), start)
    df = pd.DataFrame({k: columns[k] for k in ("user_id", "product_id", "event_type", "occurred_at")})
    df["occurred_at"] = pd.to_datetime(df["occurred_at"], unit="us", utc=True)
    for column in ("user_id", "product_id"):
        df[column] = pd.factorize(df[column])[0]
    return stats(df, 60, len(catalog))


def conditional(s: dict[str, float]) -> np.ndarray:
    rates = np.array([1.0, s["tryon_per_view"], s["like_per_view"], s["cart_per_view"], s["purchase_per_view"]])
    return rates[1:] / rates[:-1]


def evaluate(cfg: dict, catalog: pd.DataFrame, target: dict[str, float], rates: np.ndarray, rounds: int, seed: int):
    """Chạy `rounds` lần, mỗi lần sửa `a` của phễu; trả về (loss, cfg đã đo, thống kê) của lần tốt nhất.

    Loss = tổng bình phương chênh lệch log của 3 đại lượng SEARCHED và 4 tỉ lệ phễu."""
    cfg = copy.deepcopy(cfg)
    best = None
    for _ in range(rounds):
        s = measure(cfg, catalog, seed)
        loss = float(sum(np.log(s[key] / target[key]) ** 2 for key in SEARCHED) + (np.log(conditional(s) / rates) ** 2).sum())
        if best is None or loss < best[0]:
            best = (loss, copy.deepcopy(cfg), s)
        for step, want, got in zip(STEPS, rates, conditional(s)):
            cfg["funnel"][step]["a"] = round(cfg["funnel"][step]["a"] + logit(want) - logit(got), 3)
    return best


def polish(path: Path, catalog: pd.DataFrame, real: dict[str, float], rates: np.ndarray, rounds: int, seed: int) -> None:
    """Giữ nguyên các tham số đã tìm, chỉ chỉnh `a` của phễu và `activity_scale` (số sự kiện/người); ghi lần khớp nhất."""
    text = path.read_text(encoding="utf-8")
    cfg, best = yaml.safe_load(text), None
    for i in range(rounds):
        s = measure(cfg, catalog, seed)
        volume = s["events_per_user_mean"] / real["events_per_user_mean"]
        loss = float((np.log(conditional(s) / rates) ** 2).sum() + np.log(volume) ** 2)
        print(i, round(loss, 4), conditional(s).round(3), round(volume, 3), {k: s[k] for k in SEARCHED}, flush=True)
        if best is None or loss < best[0]:
            best = (loss, copy.deepcopy(cfg))
        for step, want, got in zip(STEPS, rates, conditional(s)):
            cfg["funnel"][step]["a"] = round(cfg["funnel"][step]["a"] + 0.8 * (logit(want) - logit(got)), 3)
        cfg["persona"]["activity_scale"] = round(cfg["persona"]["activity_scale"] / volume, 5)
    header = "".join(line for line in text.splitlines(keepends=True) if line.startswith("#"))
    path.write_text(header + yaml.safe_dump(best[1], sort_keys=False, allow_unicode=True), encoding="utf-8")


def main() -> None:
    from joblib import Parallel, delayed

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", type=Path, default=Path("configs/sim.yaml"))
    parser.add_argument("--stats", type=Path, required=True, help="đầu ra của behavior_stats, có `taobao` và `sim_old`")
    parser.add_argument("--catalog-url", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--trace", type=Path, default=Path("reports/calibrated/calibration_trace.json"))
    parser.add_argument("--candidates", type=int, default=32)
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--seed", type=int, default=7, help="khác seed 42 của lần mô phỏng thật")
    parser.add_argument("--polish", type=int, default=0, help="chỉ tinh chỉnh phễu + activity của --out, N vòng")
    args = parser.parse_args()

    measured = read_json(args.stats) or fail(f"{args.stats} not found")
    real, old = measured["taobao"], measured["sim_old"]
    catalog = load_catalog("api", args.catalog_url)
    cfg = yaml.safe_load(args.base.read_text(encoding="utf-8"))
    days, n_sessions, views = int(cfg["days"]), real["sessions_per_user_mean"], real["views_per_session_mean"]

    # CV^2(sự kiện/người) ~ 1/shape + 1/phiên + CV^2(lượt xem/phiên)/phiên (Gamma-Poisson).
    shape = 1 / (real["events_per_user_cv"] ** 2 - 1 / n_sessions - (views - 1) / views**2 / n_sessions)
    cfg["catalog"]["url"] = args.catalog_url
    cfg["persona"] |= {"activity_shape": round(shape, 3), "activity_scale": round(n_sessions / days / shape, 5)}
    cfg["session"] |= {"view_rate": round(views - 1, 3), "view_gap_s": [5, 250]}
    cfg["funnel"]["max_purchases_per_user"] = int(real["purchases_per_user_p99"])
    like = real["cart_per_view"] / CART_GIVEN_LIKE
    rates = np.array([old["tryon_per_view"], like / old["tryon_per_view"], CART_GIVEN_LIKE, real["purchase_per_cart"]])

    for step, value in FUNNEL_START.items():
        cfg["funnel"][step]["a"] = value

    if args.polish:
        return polish(args.out, catalog, real, rates, args.polish, args.seed)

    rng = np.random.default_rng(args.seed)
    trials = []
    for _ in range(args.candidates):
        trial = copy.deepcopy(cfg)
        trial["utility"]["noise_scale"] = round(float(rng.uniform(0.5, 2.5)), 2)
        trial["session"] |= {
            "t_browse": round(float(rng.uniform(1.0, 3.0)), 2), "browse_share": round(float(rng.uniform(0.3, 0.9)), 2),
            "home_pop_share": round(float(rng.uniform(0.3, 1.0)), 2), "k": int(rng.integers(12, 41)),
        }
        trial["persona"]["pop_bias_max"] = round(float(rng.uniform(0.5, 4.0)), 2)
        trials.append(trial)
    results = Parallel(n_jobs=args.jobs)(delayed(evaluate)(t, catalog, real, rates, 3, args.seed) for t in trials)
    results.sort(key=lambda item: item[0])
    refined = Parallel(n_jobs=args.jobs)(delayed(evaluate)(r[1], catalog, real, rates, 4, args.seed) for r in results[:REFINED])
    loss, best, final = min(refined, key=lambda item: item[0])

    header = (
        "# GENERATED bởi recsys.s1_sources.calibrate_sim: tham số simulator hiệu chỉnh theo Taobao UserBehavior (KDD 2018).\n"
        "# Thuật toán simulator không đổi; bảng nguồn từng số: reports/calibrated/COMPARISON.md.\n"
    )
    args.out.write_text(header + yaml.safe_dump(best, sort_keys=False, allow_unicode=True), encoding="utf-8")
    trace = [{"loss": r[0], "persona": r[1]["persona"]["pop_bias_max"], "session": r[1]["session"],
              "noise_scale": r[1]["utility"]["noise_scale"], **{k: r[2][k] for k in SEARCHED}} for r in results]
    write_json({"trials": trace, "final_loss": loss, "final_stats": final, "seed": args.seed}, args.trace)
    print(pd.DataFrame({"taobao": real, "sim_old": old, "sim_calibrated": final}).round(4).to_string())
    print(pd.DataFrame(trace).drop(columns="session").head(8).to_string())
    print(yaml.safe_dump(best, sort_keys=False))


if __name__ == "__main__":
    main()
