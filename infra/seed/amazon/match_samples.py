"""Sửa 5 ảnh thử đúng theo lời chủ dự án tả khi soát (19/12/2026), chạy ngay sau fix_bridges.py.

- B0927C6CK2 Joopin Hippie Round: thêm thanh vàng thẳng ngang dưới cầu, lấy điểm ảnh của thanh trong ảnh sản phẩm.
- B09YTSZ33T YDAOWKN: hai thanh ngang khoảng 2 mm (trên) và 5 mm (dưới), tính theo gọng rộng 140 mm.
- B08KD6NL46 TOREGE: một cầu nối dày khoảng 6 mm, giữa nhô lên; tròng màu xanh dương như ảnh chính.
- B0924XVXYK AIEYEZO: cầu là thanh ngang thẳng.
- B07FKQLSN9 AkoaDa: gọng nâu trong, đậm ở trên nhạt dần xuống dưới.

Chạy từ ml/recommendation: .venv/Scripts/python.exe ../../infra/seed/amazon/match_samples.py
"""

import numpy as np
from PIL import Image
from scipy import ndimage

from build_tryon_cutouts import OUT, ROOT
from build_tryon_templates import LENS_ALPHA, TINTED_ALPHA, lens_masks

MM = 938 / 140  # điểm ảnh mỗi mm: gọng rộng 140 mm chiếm 938 điểm ảnh
MID = 472


def over(px, color, cover):
    """Vẽ chồng lên ảnh RGBA chưa nhân alpha."""
    under = px[..., 3] / 255
    total = cover + under * (1 - cover)
    mixed = (color * cover[..., None] + px[..., :3] * (under * (1 - cover))[..., None]) / np.maximum(total, 1e-6)[..., None]
    hit = cover > 0.004
    px[..., :3][hit], px[..., 3][hit] = mixed[hit], (total * 255)[hit]


def hippie(px, lens, gap):
    photo = Image.open(ROOT / "ml/recommendation/data/amazon/images_angles/B0927C6CK2__main_hi.png").convert("RGB")
    s = 0.42 * photo.width / 1000  # toạ độ đo trên khung phóng 1000: x 480..655, y 596..640
    bar = photo.crop((round(0.3 * photo.width + 480 * s), round(596 * s), round(0.3 * photo.width + 655 * s), round(640 * s)))
    rows = np.asarray(bar).astype(float).mean(1)
    dark = np.nonzero(rows.min(1) < 244)[0]
    rows = rows[dark.min() : dark.max() + 1]
    y0, thick = 262, 17
    tone = np.dstack([np.interp(np.linspace(0, len(rows) - 1, thick), np.arange(len(rows)), rows[:, c]) for c in range(3)])[0]
    tone = tone * np.array([0.97, 0.88, 0.68])  # bớt loá trắng, giữ sắc vàng của gọng
    layer, cover = np.zeros_like(px[..., :3]), np.zeros(px.shape[:2])
    layer[y0 : y0 + thick] = tone[:, None]
    cover[y0 : y0 + thick] = 1
    cover[[y0, y0 + thick - 1]] = 0.6
    # Thanh nằm sau viền: chỉ vẽ chỗ viền chưa phủ, chạm tới viền hai bên.
    behind = 1 - np.where(lens, 1, px[..., 3] / 255)
    over(px, layer, cover * gap * behind)


def aviator(px, lens, gap):
    solid = (px[:, MID, 3] > 100).astype(int)
    edge = np.nonzero(np.diff(solid))[0] + 1  # trên: edge0..edge1, dưới: edge2..edge3
    up, down = edge[1] - edge[0] - round(2 * MM), edge[3] - edge[2] - round(5 * MM)
    alpha = px[..., 3].copy()
    rows = np.arange(px.shape[0])
    hole = np.zeros_like(alpha, bool)
    for x in np.nonzero(gap.any(0))[0]:
        a = np.nonzero((alpha[edge[1] - 4 : edge[2] + 4, x] < 100))[0]
        if len(a) > 8:
            hole[edge[1] - 4 + a.min() : edge[1] - 4 + a.max() + 1, x] = True
    grown = hole.copy()
    for n in range(1, up + 1):
        grown[:-n] |= hole[n:]
    for n in range(1, down + 1):
        grown[n:] |= hole[:-n]
    ring = ndimage.gaussian_filter(grown.astype(float), 1)
    px[..., 3] = np.where(gap & ~lens, alpha * (1 - np.where(grown & (ndimage.distance_transform_edt(grown) > 2), 1, ring)), alpha)
    # viền sáng quanh lỗ đã mất: tô lại mép cho liền màu
    near = (ndimage.distance_transform_edt(~grown) < 5) & ~grown & gap & ~lens
    px[..., :3][near] = px[..., :3][near] * 0.35 + np.array([62, 62, 63]) * 0.65
    solid = (px[:, MID, 3] > 100).astype(int)
    print("YDAOWKN mm:", (np.diff(np.nonzero(np.diff(solid))[0])[::2] / MM).round(1), rows.size)


def torege(px, lens, gap):
    h, w = lens.shape
    yy, xx = np.mgrid[:h, :w]
    top = int(np.nonzero(px[:, MID, 3] > 100)[0].min())
    thick = 6 * MM
    to_lens = ndimage.distance_transform_edt(~lens)
    u = np.abs(xx - MID) / 52
    under = top + thick + 190 * np.clip(u - 0.62, 0, 1) ** 1.8  # phẳng ở giữa, uốn xuống hai bên
    allowed = (yy <= under) | (to_lens <= 25) | (yy > 246)  # dưới đó là viền và đệm mũi, giữ nguyên
    soft = ndimage.gaussian_filter(allowed.astype(float), 3)
    px[..., 3] = np.where(gap & (yy > top + thick - 6) & (yy < 250) & ~lens, px[..., 3] * np.clip((soft - 0.35) / 0.3, 0, 1), px[..., 3])
    # phần nhô giữa cầu: gờ nổi cao hơn cầu một chút, sáng ở giữa, có hai mép
    shape = np.clip((34 - np.abs(xx - MID)) / 2, 0, 1) * np.clip((top + thick - 1 - yy) / 2, 0, 1)
    crown = top - 7 * np.clip(1 - (np.abs(xx - MID) / 36) ** 4, 0, 1)
    shape = shape * np.clip(yy - crown + 0.5, 0, 1)
    t = np.clip((yy - crown) / thick, 0, 1)
    light = 50 + 46 * np.exp(-(((t - 0.22) / 0.16) ** 2)) - 16 * t
    light = light - 26 * np.exp(-(((np.abs(xx - MID) - 31) / 2.4) ** 2))
    over(px, np.repeat(light[..., None], 3, 2) * np.array([1, 1.0, 1.01]), shape)
    px[..., 3][(to_lens > 20) & (yy > np.nonzero(lens.any(1))[0].max() - 8)] = 0  # vệt bóng đổ dưới gọng
    # tròng xanh dương như ảnh chính, sáng hơn ở dưới
    ys = np.nonzero(lens.any(1))[0]
    v = np.clip((yy - ys.min()) / np.ptp(ys), 0, 1)[..., None]
    px[..., :3][lens] = (np.array([84, 128, 150.0]) * (1 - v) + np.array([128, 184, 208.0]) * v)[lens]


def steampunk(px, lens, gap):
    alpha = px[..., 3]
    bar = [x for x in range(MID - 76, MID + 77) if (alpha[:230, x] > 120).any()]
    top = {x: int(np.argmax(alpha[:, x] > 120)) for x in bar}
    level = 150
    out = px.copy()
    for x in bar:
        line, t = px[:, x], top[x]
        solid = line[:, 3] > 120
        end = t + int(np.argmin(solid[t:]))  # hết đoạn liền đầu tiên
        leg = end > 205
        out[: end + 1, x] = 0
        if leg:  # chân cầu: giữ đầu dưới, kéo đầu trên lên ngang thanh
            ys = np.arange(level, end)
            src = t + (ys - level) * (end - 1 - t) / max(end - 1 - level, 1)
        else:  # thanh ngang: dày đều, dời về cùng một hàng
            ys = np.arange(level, level + 24)
            src = t + (ys - level) * (end - 1 - t) / 23
        low = np.clip(np.floor(src).astype(int), 0, len(line) - 2)
        out[ys, x] = line[low] * (1 - (src - low))[:, None] + line[low + 1] * (src - low)[:, None]
        out[ys, x, 3] = 255
    for c in range(3):  # bớt sọc dọc do dời từng cột
        out[level : level + 24, bar[0] : bar[-1] + 1, c] = ndimage.gaussian_filter(out[level : level + 24, bar[0] : bar[-1] + 1, c], (0.5, 0.8))
    yy, xx = np.mgrid[: px.shape[0], : px.shape[1]]
    for x, side in ((bar[0] + 9, -1), (bar[-1] - 9, 1)):  # bo hai góc ngoài của thanh
        corner = ((xx - x) * side > 0) & (np.abs(xx - x) < 11) & (yy < level + 9)
        out[..., 3] = np.where(corner, out[..., 3] * np.clip(9.5 - np.hypot(xx - x, yy - level - 9), 0, 1), out[..., 3])
    px[:] = np.where(lens[..., None], px, out)


def akoada(px, lens, gap):
    ys = np.nonzero(px[..., 3].any(1))[0]
    v = np.clip((np.arange(px.shape[0]) - ys.min()) / np.ptp(ys), 0, 1)[:, None, None]
    tone = np.array([150, 98, 72.0]) * (1 - v) + np.array([206, 164, 132.0]) * v
    light = px[..., :3].mean(2, keepdims=True) / 205
    body = np.clip(tone * np.clip(light, 0.55, 1.22), 0, 255)
    px[..., :3] = np.where(lens[..., None], px[..., :3], px[..., :3] * 0.3 + body * 0.7)
    px[..., 3] = np.where(lens, px[..., 3], px[..., 3] * 0.93)  # nhựa trong: hơi thấy da


JOBS = {"B0927C6CK2": hippie, "B09YTSZ33T": aviator, "B08KD6NL46": torege, "B0924XVXYK": steampunk, "B07FKQLSN9": akoada}


def main() -> None:
    for asin, change in JOBS.items():
        path = OUT / f"{asin}.png"
        px = np.asarray(Image.open(path).convert("RGBA")).astype(float).copy()
        left, right = lens_masks(px[..., 3].astype(np.uint8))[:2]
        lens, gap = left | right, np.zeros(left.shape, bool)
        rows = np.nonzero(left.any(1) & right.any(1))[0]
        for y in range(len(gap)):
            row = np.clip(y, rows.min(), rows.max())
            gap[y, np.nonzero(left[row])[0].max() + 1 : np.nonzero(right[row])[0].min()] = True
        change(px, lens, gap)
        alpha = np.clip(np.round(px[..., 3]), 0, 255)
        alpha = np.where(~lens & np.isin(alpha, [LENS_ALPHA, TINTED_ALPHA]), alpha + 1, alpha)
        Image.fromarray(np.dstack([np.clip(px[..., :3], 0, 255), alpha]).astype(np.uint8), "RGBA").save(path, optimize=True)


if __name__ == "__main__":
    main()
