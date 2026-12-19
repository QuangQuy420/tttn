"""Trang soát kính: một ô cho mỗi kính đang bán, đúng thứ tự mặc định của shop, gói gọn trong một file HTML.

Sau qc_cutouts.py: .venv/Scripts/python.exe ../../infra/seed/amazon/build_review_page.py
"""

import base64
import html
import io
import json
import math
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import numpy as np
from PIL import Image

from build_tryon_cutouts import HERE, IMAGES, ROOT
from build_tryon_templates import FRAMES
from qc_cutouts import listing

sys.path.insert(0, str(ROOT / "ml/recommendation/src"))
from recsys.experiments.vto_fit_error import ANCHORS, FACES, face_path, pose  # noqa: E402

OUT = ROOT / "ml/recommendation/reports/review_sheet"
PHOTOS = IMAGES.parent / "review_photos"
BACKUP = ROOT / "backups/20261219-bridge/frames/amazon"
FACE = "face.png"  # ảnh mẫu duy nhất không đeo sẵn kính
SHAPES = {"ROUND": "Tròn", "SQUARE": "Vuông", "OVAL": "Bầu dục", "CAT_EYE": "Mắt mèo", "AVIATOR": "Phi công", "RECTANGLE": "Chữ nhật", "WAYFARER": "Wayfarer", "RIMLESS": "Không viền"}


def embed(image: Image.Image, quality: int = 80) -> str:
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, "WEBP", quality=quality)
    return "data:image/webp;base64," + base64.b64encode(buffer.getvalue()).decode()


def product_photo(product: dict) -> Image.Image | None:
    shown = [i for i in product["images"] if i["kind"] == "GALLERY"]
    url = next((i["imageUrl"] for i in shown if i["isThumbnail"]), shown[0]["imageUrl"] if shown else None)
    if url is None:
        return None
    if url.startswith("/"):
        path = ROOT / "web/public" / url.lstrip("/")
    else:
        path = PHOTOS / url.rsplit("/", 1)[-1]
        local = IMAGES / f"{product['sku'].removeprefix('AMZ-')}.jpg"
        if local.exists():
            path = local
        elif not path.exists():
            PHOTOS.mkdir(exist_ok=True)
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            path.write_bytes(urllib.request.urlopen(request, timeout=30).read())
    image = Image.open(path).convert("RGBA")
    board = Image.new("RGBA", image.size, "white")
    board.alpha_composite(image)
    board.thumbnail((360, 300), Image.LANCZOS)
    return board


@lru_cache(None)
def wear(file: str, width: int = 480) -> Image.Image:
    """Đeo kính lên ảnh mẫu bằng đúng công thức đặt kính của web (điểm neo tâm tròng)."""
    face, frame = FACES[FACE], Image.open(FRAMES / file).convert("RGBA")
    photo = Image.open(face_path(FACE)).convert("RGBA")
    at = pose(face, ANCHORS[file])
    size = (round(at["width"] * at["squeeze"]), round(at["width"] * frame.height / frame.width))
    layer = Image.new("RGBA", photo.size)
    layer.paste(frame.resize(size, Image.LANCZOS), (round(at["c"][0] - size[0] / 2), round(at["c"][1] - size[1] * at["ay"])))
    photo.alpha_composite(layer.rotate(-math.degrees(at["roll"]), center=tuple(at["c"]), resample=Image.BICUBIC))
    nose = np.array(face["p"]["168"]) * [face["w"], face["h"]]
    reach = abs(face["p"]["454"][0] - face["p"]["234"][0]) * face["w"] * 0.72
    crop = photo.crop((int(nose[0] - reach), int(nose[1] - reach * 0.5), int(nose[0] + reach), int(nose[1] + reach * 0.6)))
    return crop.resize((width, round(width * crop.height / crop.width)), Image.LANCZOS)


def bridge(path, width: int = 260) -> Image.Image:
    frame = Image.open(path).convert("RGBA")
    board = Image.new("RGBA", frame.size, (226, 190, 165))
    board.alpha_composite(frame)
    return board.crop((290, 60, 655, 400)).resize((width, round(width * 340 / 365)), Image.LANCZOS)


def tile(number: int, product: dict, flags: list) -> str:
    file = next((i["imageUrl"] for i in product["images"] if i["kind"] == "TRY_ON"), "").removeprefix("/products/frames/")
    source = "Cũ" if not product["sku"].startswith("AMZ-") else "Minh hoạ" if not file else "Amazon, đối xứng" if "/mirrored/" in file else "Amazon, ảnh thẳng"
    photo = product_photo(product)
    name = html.escape(product["name"])
    notes = "".join(f"<li><b>{rule}</b> {html.escape(text)}</li>" for rule, text in flags)
    picture = f'<img src="{embed(photo)}" alt="Ảnh sản phẩm" loading="lazy">' if photo else "<p>Không có ảnh</p>"
    worn = f'<img src="{embed(wear(file))}" alt="Đeo thử" loading="lazy">' if file else "<p>Hình minh hoạ, không có ảnh thử</p>"
    color = html.escape(next((v["color"] for v in product["variants"] if "(tham khảo)" not in v["color"]), ""))
    return f"""<article id="k{number}" data-number="{number}" data-flag="{int(bool(flags))}">
<header><strong>#{number}</strong><label><input type="checkbox"> Sai</label></header>
<div class="pair"><div class="photo">{picture}</div><div>{worn}</div></div>
<h2 title="{name}">{name}</h2>
<p>{source} · trang {(number - 1) // 8 + 1} · {SHAPES[product["frameShape"]]} · {html.escape(product["material"] or "")}<br>{color}</p>
{f'<ul>{notes}</ul>' if notes else ''}</article>"""


PAGE = """<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Soát 260 kính</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.45 "Segoe UI",system-ui,sans-serif;color:#1c2320;background:#eef0ee}
.top{position:sticky;top:0;z-index:2;background:#fff;border-bottom:1px solid #cfd5d1;padding:12px 20px;display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center}
h1{font-size:19px;margin:0}.top p{margin:0;flex:1 1 320px}button,input[type=number]{font:inherit;padding:6px 12px;border:1px solid #8b958f;border-radius:6px;background:#fff}
button{cursor:pointer}button:hover{background:#eef0ee}:focus-visible{outline:2px solid #14624a;outline-offset:2px}input[type=number]{width:84px}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,400px),1fr));gap:14px;padding:16px 20px}
article{background:#fff;border:1px solid #d7dcd8;border-radius:8px;padding:10px;scroll-margin-top:90px;content-visibility:auto;contain-intrinsic-size:auto 330px}
article.bad{border-color:#b3261e;box-shadow:0 0 0 2px #b3261e}header{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}header strong{font-size:22px}
label{cursor:pointer;padding:4px 8px}.pair{display:grid;grid-template-columns:1fr 1.25fr;gap:8px}.pair img{width:100%;display:block;border-radius:4px}.photo{display:flex;align-items:center;background:#fff}
h2{font-size:15px;font-weight:600;margin:8px 0 2px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}article p{margin:0;color:#4d5852;font-size:14px}
ul{margin:8px 0 0;padding:8px 8px 8px 24px;background:#fff3d6;border-radius:4px;font-size:14px}body.only article[data-flag="0"]{display:none}
section{padding:0 20px 30px}section h2{font-size:19px}.bridges{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:12px}figure{margin:0;background:#fff;padding:8px;border-radius:6px}
figure div{display:grid;grid-template-columns:1fr 1fr;gap:4px}figure img{width:100%}figcaption{font-size:14px;margin-top:4px}
</style></head><body><div class="top"><h1>Soát __COUNT__ kính</h1>
<p>Thứ tự giống trang chủ của shop (mới nhất trước, 8 kính một trang). Kính nào sai thì <b>báo số thứ tự</b>, ví dụ “#12, #45”, hoặc tích “Sai” rồi bấm chép. Ô vàng là máy nghi ngờ, chưa chắc sai.</p>
<label>Tới số <input type="number" id="go" min="1" max="__COUNT__"></label><button id="only" aria-pressed="false">Chỉ xem kính bị nghi (__FLAGS__)</button><button id="copy">Chép số đã tích (<span id="n">0</span>)</button></div>
<main>__TILES__</main>
<section><h2>Cầu kính của 54 kính từng dựng đối xứng: trước và sau</h2><div class="bridges">__BRIDGES__</div></section>
<script>
const key="soat-kinh",saved=new Set(JSON.parse(localStorage.getItem(key)||"[]")),n=document.getElementById("n");
const show=()=>{n.textContent=saved.size};
document.querySelectorAll("article").forEach(a=>{const id=+a.dataset.number,box=a.querySelector("input");box.checked=saved.has(id);a.classList.toggle("bad",box.checked);
box.onchange=()=>{box.checked?saved.add(id):saved.delete(id);a.classList.toggle("bad",box.checked);localStorage.setItem(key,JSON.stringify([...saved]));show()}});show();
document.getElementById("go").onchange=e=>document.getElementById("k"+e.target.value)?.scrollIntoView();
document.getElementById("only").onclick=e=>e.target.setAttribute("aria-pressed",document.body.classList.toggle("only"));
document.getElementById("copy").onclick=async()=>{const t=[...saved].sort((a,b)=>a-b).map(x=>"#"+x).join(", ");try{await navigator.clipboard.writeText(t)}catch{prompt("Chép dòng này:",t)}};
</script></body></html>"""


def main() -> None:
    products = listing()
    report = {r["sku"]: r["flags"] for r in json.loads((HERE / "qc_report.json").read_text(encoding="utf-8"))}
    with ThreadPoolExecutor(6) as pool:
        tiles = list(pool.map(lambda item: tile(item[0], item[1], report[item[1]["sku"]]), enumerate(products, 1)))
    number = {p["sku"].removeprefix("AMZ-"): i for i, p in enumerate(products, 1)}
    bridges = []
    for old in sorted((BACKUP / "mirrored").glob("*.png")):
        new = next(p for p in (FRAMES / "amazon" / old.name, FRAMES / "amazon/mirrored" / old.name) if p.exists())
        kind = "vẫn dựng đối xứng" if new.parent.name == "mirrored" else "đã thay bằng ảnh thẳng thật"
        bridges.append(f'<figure><div><img src="{embed(bridge(old))}" alt="Trước"><img src="{embed(bridge(new))}" alt="Sau"></div><figcaption>#{number[old.stem]} · {old.stem}<br>{kind}</figcaption></figure>')
    page = PAGE.replace("__COUNT__", str(len(products))).replace("__FLAGS__", str(sum(bool(f) for f in report.values())))
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(page.replace("__TILES__", "\n".join(tiles)).replace("__BRIDGES__", "\n".join(bridges)), encoding="utf-8")
    print(len(tiles), "ô,", round((OUT / "index.html").stat().st_size / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
