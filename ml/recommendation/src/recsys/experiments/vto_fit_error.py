"""Sai lệch tâm tròng kính so với con ngươi khi thử kính, trước và sau khi đặt theo điểm neo.

Công thức chép lại từ `web/src/lib/vto/pose.ts` (hệ số rộng mặc định). Điểm mốc khuôn mặt trong
`reports/vto_face_landmarks.json` do MediaPipe trả về trên 5 ảnh chân dung có sẵn trong repo.

    python -m recsys.experiments.vto_fit_error
"""
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[5]
FRAMES = ROOT / "web/public/products/frames"
FACES = json.loads((ROOT / "ml/recommendation/reports/vto_face_landmarks.json").read_text())
ANCHORS = json.loads((ROOT / "web/src/lib/vto/frameAnchors.json").read_text())


def face_path(name: str) -> Path:
    return ROOT / ("e2e/fixtures" if name == "face.png" else "web/public/thumbnails") / name


def pose(face: dict, anchors: dict | None, ratio: float = 1.0) -> dict:
    p = {int(k): np.array(v) * [face["w"], face["h"]] for k, v in face["p"].items()}
    eyes = p[263] - p[33]
    roll, eye_dist = math.atan2(eyes[1], eyes[0]), float(np.hypot(*eyes))
    squeeze = max(math.cos(face["yaw"]), 0.35)
    if anchors is None:
        centre = p[168] + 0.05 * eye_dist * np.array([-math.sin(roll), math.cos(roll)])
        return {"c": centre, "width": 1.55 * eye_dist / squeeze, "roll": roll, "squeeze": squeeze, "ay": 0.4}
    span = anchors["outer"][1] - anchors["outer"][0]
    width = float(np.hypot(*(p[356] - p[127]))) * ratio / squeeze / span
    centre = (p[33] + p[133] + p[362] + p[263]) / 4
    return {"c": centre, "width": width, "roll": roll, "squeeze": squeeze, "ay": (anchors["left"][1] + anchors["right"][1]) / 2}


def lens_errors(face: dict, anchors: dict, at: dict, aspect: float) -> tuple[float, float]:
    """(sai lệch trung bình hai mắt, phần lệch dọc), theo % khoảng cách hai con ngươi."""
    size = np.array([face["w"], face["h"]])
    pupils = [np.array(face["p"][k]) * size for k in ("468", "473")]
    axis_x = np.array([math.cos(at["roll"]), math.sin(at["roll"])])
    axis_y = np.array([-axis_x[1], axis_x[0]])
    total, vertical = [], []
    for side, pupil in zip(("left", "right"), pupils):
        u, v = anchors[side]
        lens = at["c"] + axis_x * (u - 0.5) * at["width"] * at["squeeze"] + axis_y * (v - at["ay"]) * at["width"] * aspect
        total.append(np.hypot(*(lens - pupil)))
        vertical.append(abs((lens - pupil) @ axis_y))
    pupil_distance = np.hypot(*(pupils[1] - pupils[0]))
    return float(np.mean(total) / pupil_distance * 100), float(np.mean(vertical) / pupil_distance * 100)


def main() -> None:
    groups = {
        "10 ảnh cũ": [k for k in ANCHORS if "/" not in k],
        "cắt chính diện": [k for k in ANCHORS if k.startswith("amazon/") and "mirrored" not in k],
        "dựng đối xứng": [k for k in ANCHORS if "mirrored" in k],
        "14 gọng mẫu": [k for k in ANCHORS if k.startswith("templates/")],
    }
    aspect = {k: (lambda s: s[1] / s[0])(Image.open(FRAMES / k).size) for k in ANCHORS}
    print("nhóm | trước: tổng, dọc | sau: tổng, dọc (% khoảng cách hai con ngươi) | số cặp tốt hơn")
    for group, files in groups.items():
        pairs = [(f, face) for f in files for face in FACES.values()]
        old = np.array([lens_errors(face, ANCHORS[f], pose(face, None), aspect[f]) for f, face in pairs])
        new = np.array([lens_errors(face, ANCHORS[f], pose(face, ANCHORS[f]), aspect[f]) for f, face in pairs])
        print(group, old.mean(0).round(1), new.mean(0).round(1), f"{(new[:, 0] < old[:, 0]).mean():.0%}")
    for name, face in FACES.items():
        files = list(ANCHORS)
        scale = np.hypot(*((np.array(face["p"]["473"]) - face["p"]["468"]) * [face["w"], face["h"]])) / 100
        old = np.mean([lens_errors(face, ANCHORS[f], pose(face, None), aspect[f]) for f in files], 0) * scale
        new = np.mean([lens_errors(face, ANCHORS[f], pose(face, ANCHORS[f]), aspect[f]) for f in files], 0) * scale
        temples = np.hypot(*((np.array(face["p"]["356"]) - face["p"]["127"]) * [face["w"], face["h"]]))
        before = pose(face, None)
        print(f"{name}: {old[0]:.1f} -> {new[0]:.1f} px; gọng/bề ngang mặt trước {before['width'] * before['squeeze'] / temples:.2f}")


if __name__ == "__main__":
    main()
