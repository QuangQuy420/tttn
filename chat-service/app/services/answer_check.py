"""Checks Gemini's final text against the catalog before the customer sees it."""
import re

from app.repositories.product_client import Glasses

MAX_CARDS = 4

_CODE = re.compile(r"\s*\[\[([^\[\]]*)\]\]")
# Group 1: "1.290.000đ", "1,290,000 VND", "590000 đồng". Groups 2-3: "590k", "1,3 triệu".
_AMOUNT = re.compile(
    r"(?<![\d.,])(?:"
    r"(\d{1,3}(?:[.,]\d{3})+(?:\s?(?:₫|vnđ|vnd|đồng|đ)(?!\w))?"
    r"|\d{4,}\s?(?:₫|vnđ|vnd|đồng|đ)(?!\w))"
    r"|(\d+(?:[.,]\d+)?)\s?(k|nghìn|ngàn|triệu|tr)(?!\w)"
    r")",
    re.IGNORECASE,
)
# A price written in words ("bốn trăm nghìn đồng") cannot be compared, so it is replaced too.
_DIGIT_WORDS = "một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười|mươi|mốt|tư|lăm|trăm|linh|lẻ|rưỡi"
_AMOUNT_IN_WORDS = re.compile(
    rf"(?<!\w)(?:{_DIGIT_WORDS})(?:\s+(?:{_DIGIT_WORDS}|nghìn|ngàn|triệu))*"
    r"\s+(?:nghìn|ngàn|triệu)(?:\s+(?:rưỡi|đồng))*(?!\w)",
    re.IGNORECASE,
)
_UNKNOWN_PRICE = "(giá xem ở thẻ kính)"
_STOCK_NUMBER = re.compile(
    r"(?<!\w)(còn)(?:\s+(?:lại|đúng|khoảng|hơn|tới|đến))*\s+\d+\s*(?:chiếc|cái|cặp|sản phẩm)(?!\w)",
    re.IGNORECASE,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def extract_products(
    text: str, seen: dict[str, Glasses], catalog: list[Glasses]
) -> tuple[str, list[Glasses], bool]:
    """`(text without codes, products to show as cards, every code is real)`. Products read for
    this question win (live price and stock); names written without a code are found too."""
    known = {item.sku.upper(): item for item in catalog}
    known.update({sku.upper(): item for sku, item in seen.items()})
    codes = [code.strip().upper() for code in _CODE.findall(text)]
    clean = _CODE.sub("", text).strip()
    lowered = clean.lower()
    named = sorted(
        (sku for sku, item in known.items() if item.name.lower() in lowered),
        key=lambda sku: lowered.index(known[sku].name.lower()),
    )
    ordered = dict.fromkeys([*codes, *named])
    products = [known[code] for code in ordered if code in known][:MAX_CARDS]
    return clean, products, all(code in known for code in codes)


def replace_unknown_prices(
    text: str, allowed_prices: set[int], customer_text: str, has_cards: bool = True
) -> str:
    """Replaces every money amount that is neither in `allowed_prices` (read from the database)
    nor an amount the customer wrote themselves ("dưới 1 triệu")."""
    allowed = allowed_prices | {_amount_of(match) for match in _AMOUNT.finditer(customer_text)}

    def check(match: re.Match[str]) -> str:
        return match.group(0) if _amount_of(match) in allowed else _UNKNOWN_PRICE

    text = _AMOUNT_IN_WORDS.sub(_UNKNOWN_PRICE, _AMOUNT.sub(check, text))
    if has_cards:
        return text
    # No card to look at: leave the sentences with an unknown price out. Line by line, so lists
    # keep their lines.
    lines = []
    for line in text.split("\n"):
        kept = " ".join(part for part in _SENTENCE_END.split(line) if _UNKNOWN_PRICE not in part)
        if kept or not line:
            lines.append(kept)
    return "\n".join(lines)


def hide_stock_numbers(text: str) -> str:
    """ "còn 5 chiếc" -> "còn hàng". Gemini never gets the number, so one it states is made up
    (or copied from an old answer)."""
    return _STOCK_NUMBER.sub(r"\1 hàng", text)


def prices_of(products: list[Glasses]) -> set[int]:
    return {round(item.price) for item in products} | {
        round(variant.price) for item in products for variant in item.variants
    }


def _amount_of(match: re.Match[str]) -> int:
    full, number, unit = match.groups()
    if full:
        return int(re.sub(r"\D", "", full))
    factor = 1_000_000 if unit.lower() in ("triệu", "tr") else 1_000
    return round(float(number.replace(",", ".")) * factor)
