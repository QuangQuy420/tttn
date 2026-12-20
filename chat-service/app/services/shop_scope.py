"""Keeps the bot inside this shop: no off-topic chat, no glasses or brands the shop does not sell.

Plain code around Gemini, like `guard.py`. The brand check uses a fixed list of well-known
eyewear brands minus the ones in the catalog, so a brand added to the shop is allowed at once.
A brand that is on neither list can only be caught by the system prompt.
"""
import re

from app.core.text import fold
from app.repositories.product_client import Glasses

OFF_TOPIC_MESSAGE = (
    "Câu này ngoài phần mình tư vấn rồi. Mình chỉ hỗ trợ về kính của cửa hàng (giá, dáng, màu, "
    "hãng, còn hàng hay không) và chính sách bảo hành, đổi trả. Bạn đang tìm kính kiểu nào?"
)
OUTSIDE_PRODUCT_MESSAGE = (
    "Mình chỉ giới thiệu những mẫu cửa hàng đang bán. Bạn cho mình biết tầm giá, dáng gọng, màu "
    "hoặc hãng bạn thích để mình tìm đúng mẫu nhé."
)

# Folded names (lower case, no accents, "-" as a space).
_KNOWN_BRANDS = (
    "ray ban", "rayban", "oakley", "tom ford", "dior", "chanel", "versace", "burberry", "armani",
    "dolce gabbana", "dolce and gabbana", "fendi", "celine", "cartier", "saint laurent", "ysl",
    "balenciaga", "bottega veneta", "miu miu", "michael kors", "hugo boss", "lacoste", "molsion",
    "bolon", "parim", "gentle monster", "jins", "owndays", "zenni", "lindberg", "silhouette",
    "mykita", "moscot", "maui jim", "montblanc", "tag heuer", "calvin klein", "louis vuitton",
    "hermes", "givenchy", "valentino", "bvlgari", "bulgari", "tiffany", "nike", "adidas", "puma",
    "gucci", "prada", "persol", "carrera", "vogue", "oliver peoples", "warby parker",
    "eyebuydirect",
)  # fmt: skip

_EYEWEAR = re.compile(r"\b(?:kinh|gong|trong|mat tron|mat vuong|mat dai|mat oval)\b")
_OFF_TOPIC = re.compile(
    r"\b(?:"
    r"thoi tiet|bong da|da banh|ty so|chinh tri|bau cu|tong thong|nau an|mon an|cong thuc nau"
    r"|giai toan|lam toan|phuong trinh|bai tap|viet code|lap trinh|python|javascript"
    r"|lam tho|bai tho|viet van|ke chuyen|truyen cuoi|xem phim|bai hat"
    r"|chung khoan|co phieu|bitcoin|crypto|xo so|ty gia|gia vang hom nay"
    r"|dich (?:sang|giup|cau)|tu vi|boi toan"
    r")\b"
)
# Manufacturer model codes such as "GG1170O", "VO-5285" or "RB3025".
_MODEL_CODE = re.compile(r"\b[A-Z]{1,4}-?\d{3,5}[A-Z]?\b")


def is_off_topic(question: str) -> bool:
    """A clearly off-topic question without any eyewear word. Anything less clear goes to
    Gemini, whose system prompt refuses it."""
    folded = fold(question)
    return bool(_OFF_TOPIC.search(folded)) and not _EYEWEAR.search(folded)


def find_outside_brand(text: str, catalog: list[Glasses]) -> str | None:
    """The first well-known brand in `text` that the shop does not sell."""
    sold = " | ".join(sorted({fold(item.brand) for item in catalog}))
    folded = f" {fold(text)} "
    return next(
        (brand for brand in _KNOWN_BRANDS if f" {brand} " in folded and brand not in sold), None
    )


def outside_brand_message(brand: str, catalog: list[Glasses]) -> str:
    sold = ", ".join(sorted({item.brand for item in catalog}))
    return (
        f"Cửa hàng chưa bán kính hãng {brand.title()}. Hiện shop có các hãng: {sold}. "
        "Bạn muốn mình tìm mẫu tương tự trong các hãng này không?"
    )


def mentions_outside_product(answer: str, catalog: list[Glasses]) -> bool:
    """True when the answer names a brand or a model code the shop does not have."""
    if find_outside_brand(answer, catalog) is not None:
        return True
    real = " ".join(f"{item.name} {item.sku}" for item in catalog).upper()
    return any(code.upper() not in real for code in _MODEL_CODE.findall(answer))


def names_glasses(answer: str, catalog: list[Glasses]) -> bool:
    """True when the answer talks about particular glasses, sold here or not."""
    lowered = answer.lower()
    return (
        "[[" in answer
        or any(item.name.lower() in lowered for item in catalog)
        or mentions_outside_product(answer, catalog)
    )
