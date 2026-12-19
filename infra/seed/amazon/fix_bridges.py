"""Sửa vùng sống mũi của ảnh thử kính Amazon và thêm hai đệm mũi.

1. Ảnh chụp thẳng có càng kính gập phía sau lộ ra dưới cầu kính (`BEHIND`): xoá phần đó, giữ cầu và viền.
2. Ảnh dựng đối xứng: cầu kính thường thành một khối dày vì ảnh gốc chụp nghiêng; cắt lại thành vòm.
3. Vài ảnh mất viền một bên (`MIRROR_HALF`): lấy nửa còn tốt lật sang.
4. Kính chưa thấy đệm mũi: thêm hai đệm nhỏ, đối xứng. Đệm này là HÌNH DỰNG THÊM, không có trong ảnh gốc:
   gọng dày thì cùng màu gọng, gọng kim loại thì đệm trong mờ.

Đọc ảnh chưa sửa ở `ml/recommendation/data/amazon/cutouts_raw`, ghi vào web. Chạy từ ml/recommendation, sau
pick_frontal_images.py --apply và build_tryon_mirrored.py, build_tryon_outlined.py, build_tryon_frontal.py, trước build_tryon_templates.py:
  .venv/Scripts/python.exe ../../infra/seed/amazon/fix_bridges.py
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from build_tryon_cutouts import HERE, OUT, ROOT
from build_tryon_templates import LENS_ALPHA, TINTED_ALPHA, lens_masks

RAW = ROOT / "ml/recommendation/data/amazon/cutouts_raw"
# Chỉ những kính đã xem ảnh khác của cùng sản phẩm (càng mở) và thấy thanh đó KHÔNG thuộc gọng. Mọi thanh nối hai
# tròng khác đều được giữ, gồm cả kính cầu đôi.
BEHIND = {"B0BVG2V2SV", "B07DY9JTRC"}
# Càng kính nằm ngang sau cầu kim loại: xoá đúng dải hàng này (đo bằng mắt).
BARS = {"B09MFPCTVK": (246, 274)}
MIRROR_HALF = {"B0BMGY8P7K": "left", "B0C44KVF73": "right", "B07JM8DVRH": "right", "B0BGBVP6LR": "right", "B0924XVXYK": "left", "B0936G9V3D": "left"}  # nửa còn tốt
# Xem bằng mắt: cầu dựng đối xứng đã mảnh sẵn, không cắt.
KEEP_BRIDGE = {"B007RT6LZU", "B0C51MVP85", "B0924XVXYK", "B07D1YJSTB"}
# Đã có đệm mũi thật trong ảnh, hoặc kính tròng liền không có chỗ đặt đệm.
NO_PADS = {"B0108L9POC", "B093143CRQ", "B09XY4V8MB", "B0BNC3BWT5", "B0C41NHYRV", "B073WWSSHB", "B0B88M1B9M", "B007RT6LZU"}
METAL_RIM = 19.6  # viền mỏng hơn số điểm ảnh này là gọng kim loại
THIN_PLASTIC = {"B078MGRYLC", "B07BRBT1XQ", "B0BMGY8P7K", "B0BN7FRD45", "B07QQPRXZ9", "B09YK74TW3", "B0BCXNRDY1", "B09YTSZ33T", "B00GVA9W0W", "B0932BTYTY"}


def inner_edges(left, right):
    """Mép tròng phía mũi theo từng hàng (cột), kéo dài hết chiều cao tròng."""
    w = left.shape[1]
    rows = np.nonzero(left.any(1) & right.any(1))[0]
    a = np.array([np.nonzero(left[y])[0].max() for y in rows])
    b = np.array([np.nonzero(right[y])[0].min() for y in rows])
    return rows, a, b, w


def rim_runs(solid, rows, a, b):
    """Bề dày viền phía mũi mỗi hàng, bỏ các hàng bị cầu hoặc càng kính nối liền."""
    runs = []
    for y, x0, x1 in zip(rows, a, b):
        strip = solid[y, x0 + 1 : x1]
        # Mép tròng trong có vài điểm ảnh mờ trước khi tới viền.
        sides = []
        for line in (strip, strip[::-1]):
            start = np.nonzero(line[:16])[0]
            rest = np.nonzero(~line[start[0] :])[0] if len(start) else []
            sides.append(start[0] + rest[0] if len(rest) else np.nan)
        runs.append(sides)
    return np.array(runs, float)


def fix(job):
    path, metal_hint = job
    asin, mirrored = path.stem, path.parent.name == "mirrored"
    px = np.asarray(Image.open(path).convert("RGBA")).astype(float).copy()
    if asin in MIRROR_HALF:
        flipped, half = px[:, ::-1].copy(), px.shape[1] // 2
        if MIRROR_HALF[asin] == "left":
            px[:, half:] = flipped[:, half:]
        else:
            px[:, :half] = flipped[:, :half]
        if asin == "B0BMGY8P7K":
            m = px.shape[1] // 2
            px[:, m - 14 : m + 14] = px[:, m - 15 : m - 14]  # giữa cầu: bỏ vệt sáng ở chỗ ghép
    alpha = px[..., 3]
    h, w = alpha.shape
    left, right = lens_masks(alpha.astype(np.uint8))
    lenses = left | right
    rows, a, b, _ = inner_edges(left, right)
    top, bottom = rows.min(), rows.max()
    lens_h, cy, cx = bottom - top, (top + bottom) / 2, (a.max() + b.min()) / 2
    yy, xx = np.mgrid[:h, :w]
    gap = np.zeros((h, w), bool)
    for y in range(h):
        i = int(np.clip(y - top, 0, len(rows) - 1))
        gap[y, a[i] + 1 : b[i]] = True
    solid = (alpha > 60) & ~lenses
    to_lens = ndimage.distance_transform_edt(~lenses)
    runs = rim_runs(solid, rows, a, b)
    lower = rows > cy + 0.1 * lens_h
    sample = runs[lower & (rows < bottom - 0.12 * lens_h)]
    # Bề dày viền đo ở mép dưới tròng: chỗ đó không có cầu, đệm mũi hay càng kính.
    under = []
    for x in range(int(w * 0.12), int(w * 0.88), 5):
        if lenses[:, x].any():
            y0 = np.nonzero(lenses[:, x])[0].max() + 1
            strip = solid[y0 : y0 + 70, x]
            starts = np.nonzero(strip[:9])[0]  # mép tròng có vài điểm ảnh mờ trước khi tới viền
            if len(starts):
                ends = np.nonzero(~strip[starts[0] :])[0]
                under.append(starts[0] + (ends[0] if len(ends) else 60))
    rim = float(np.clip(np.median(under) if under else 3, 3, 60))
    note = []

    if asin in BARS:
        y0, y1 = BARS[asin]
        alpha[gap & (yy >= y0) & (yy <= y1) & (to_lens > rim + 3)] = 0
        solid = (alpha > 60) & ~lenses
        note.append("xoá càng phía sau")
    if asin in BEHIND or (mirrored and asin not in KEEP_BRIDGE):
        column = [np.nonzero(solid[:, x])[0] for x in range(int(a.max()) + 2, int(b.min()) - 1)]
        first = np.array([c.min() if len(c) else np.nan for c in column])
        bar_top = float(np.nanmedian(first))
        keep = np.ones((h, w), bool)
        if asin in BEHIND:
            # Cầu thật là đoạn liền đầu tiên tính từ trên xuống ở giữa.
            c = column[len(column) // 2]
            breaks = np.nonzero(np.diff(c) > 1)[0]
            bar_bottom = c[breaks[0]] if len(breaks) else c[-1]
            near = (rows > bar_bottom + 8) & (rows < bar_bottom + 34)
            good = np.nanmedian(runs[near]) if np.isfinite(runs[near]).any() else rim
            if asin == "B0BVG2V2SV":  # đo vuông góc với mép tròng, ngay trên chỗ càng kính chen vào
                values = [to_lens[y, int(a[y - top] + n)] for y, n in zip(rows[near], runs[near, 0]) if np.isfinite(n)]
                side = np.median(values) - 1 - 6 * np.clip((yy - bar_bottom - 10) / 30, 0, 1)
            else:
                side = max(good, rim) + 2
            allowed = (yy <= bar_bottom + 4) | (to_lens <= side)
            soft = ndimage.gaussian_filter(allowed.astype(float), 3) > 0.5
            keep[gap & (yy > bar_bottom + 4) & ~soft] = False
            note.append("xoá càng phía sau")
        else:
            middle = column[len(column) // 5 : -(len(column) // 5) or None]
            run = max((len(c) for c in middle), default=0)
            limit = 0.2 * lens_h
            c = column[len(column) // 2]
            # Cầu đôi (hai thanh nối hai tròng) thì không cắt thanh nào.
            double = sum(len(part) > 3 for part in np.split(c, np.nonzero(np.diff(c) > 1)[0] + 1)) > 1
            if run > limit and not double:
                half = np.maximum((np.interp(yy[:, 0], rows, b) - np.interp(yy[:, 0], rows, a)) / 2, 8)[:, None]
                u = np.abs(xx - cx) / half
                side = min(max(rim * 1.15, 0.05 * lens_h), 0.17 * lens_h)
                arch = yy <= bar_top + limit + 0.28 * lens_h * np.clip(u, 0, 1) ** 3
                allowed = arch | (to_lens <= side)
                soft = ndimage.gaussian_filter(allowed.astype(float), 4) > 0.5
                keep[gap & ~(soft | (to_lens <= side * 0.8))] = False
                note.append("cắt lại cầu")
        if note:
            softness = ndimage.gaussian_filter(keep.astype(float), 1.1)
            softness = np.where(keep & (ndimage.distance_transform_edt(keep) > 3), 1, softness * keep)
            alpha[:] = np.where(gap & ~lenses, alpha * softness, alpha)
            solid = (alpha > 60) & ~lenses

    # Đệm mũi
    if asin not in NO_PADS:
        runs = rim_runs(solid, rows, a, b)
        zone = (rows > cy - 0.08 * lens_h) & (rows < cy + 0.32 * lens_h)
        bump = np.nanmax(runs[zone], initial=0, axis=0) if np.isfinite(runs[zone]).any() else np.zeros(2)
        metal = rim < METAL_RIM and asin not in THIN_PLASTIC
        has_pads = metal and float(np.min(bump)) > max(rim * 1.7, 22)
        if not has_pads and np.isfinite(runs[zone]).any():
            frame = px[solid & (to_lens > min(3, rim / 2)) & (to_lens < rim) & (alpha > 220)][:, :3]
            if not len(frame):
                frame = px[solid][:, :3]
            tone = np.median(frame, axis=0)
            for side in (0, 1):
                y0 = cy + (0.14 if metal else 0.1) * lens_h
                i = int(np.clip(y0 - top, 0, len(rows) - 1))
                run = runs[max(i - 4, 0) : i + 5, side]
                run = np.nanmedian(run) if np.isfinite(run).any() else rim
                edge = a[i] + run if side == 0 else b[i] - run
                inward = 1 if side == 0 else -1
                j = int(np.clip(i + 0.14 * lens_h, 0, len(rows) - 1))
                k = int(np.clip(i - 0.14 * lens_h, 0, len(rows) - 1))
                slope = ((a if side == 0 else b)[j] - (a if side == 0 else b)[k]) / max(j - k, 1)
                ry, rx = (0.12 * lens_h, 0.042 * lens_h) if metal else (0.135 * lens_h, 0.042 * lens_h)
                px0 = edge + inward * (rx + 4 if metal else rx * 0.05)
                dy = yy - y0
                dx = (xx - px0) - slope * dy
                radius = np.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
                cover = np.clip((1 - radius) * min(rx, ry) / 1.4 + 0.5, 0, 1) * ~lenses
                if metal:
                    shade = np.clip(0.5 - 0.5 * inward * dx / rx, 0, 1)
                    rim_line = np.clip(1 - np.abs(radius - 0.88) / 0.16, 0, 1)
                    color = (205 + 45 * shade)[..., None] * np.array([1, 0.985, 0.96])
                    color = color * (1 - 0.35 * rim_line[..., None])
                    opacity = cover * (0.5 + 0.3 * rim_line)
                    # cần nối đệm với viền
                    t = np.clip((xx - edge) * inward / (rx + 5), 0, 1)
                    arm = (np.abs(yy - (y0 - 0.05 * lens_h + t * 0.03 * lens_h)) < 1.7) & ((xx - edge) * inward > -2) & ((xx - edge) * inward < rx + 5)
                    paint(px, tone * 0.9, arm * 0.95 * ~lenses)
                else:
                    light = np.clip(1.12 - 0.35 * np.clip(inward * dx / rx, -1, 1), 0.75, 1.45)
                    color = np.clip(tone + (light[..., None] - 1) * 70 + 6, 0, 255)
                    opacity = cover * 0.86
                paint(px, color, opacity)
            note.append("thêm đệm " + ("trong" if metal else "cùng màu gọng"))
    a8 = np.clip(np.round(px[..., 3]), 0, 255)
    # Không để điểm ảnh gọng trùng mức alpha dành riêng cho tròng.
    a8 = np.where(~lenses & np.isin(a8, [LENS_ALPHA, TINTED_ALPHA]), a8 + 1, a8)
    out = np.dstack([np.clip(px[..., :3], 0, 255), a8]).astype(np.uint8)
    target = OUT / path.relative_to(RAW)
    Image.fromarray(out, "RGBA").save(target, optimize=True)
    return path.relative_to(RAW).as_posix(), note, round(rim, 1)


def paint(px, color, opacity):
    """Vẽ chồng (source-over) lên ảnh RGBA chưa nhân alpha."""
    under = px[..., 3] / 255
    total = opacity + under * (1 - opacity)
    mixed = (color * opacity[..., None] + px[..., :3] * (under * (1 - opacity))[..., None]) / np.maximum(total, 1e-6)[..., None]
    hit = opacity > 0.004
    px[..., :3][hit] = mixed[hit]
    px[..., 3][hit] = (total * 255)[hit]


def main() -> None:
    with ProcessPoolExecutor(5) as pool:
        rows = list(pool.map(fix, [(p, None) for p in sorted(RAW.rglob("*.png"))], chunksize=6))
    result = {name: note for name, note, _ in rows}
    print({name[-14:-4]: rim for name, _, rim in rows if rim < 22})
    (HERE / "bridge_fixes.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for key in ("xoá càng phía sau", "cắt lại cầu", "thêm đệm trong", "thêm đệm cùng màu gọng"):
        print(key, sum(key in notes for notes in result.values()))


if __name__ == "__main__":
    main()
