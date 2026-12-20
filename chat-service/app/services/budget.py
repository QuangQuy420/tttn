"""Reads the customer's budget from a question ("tầm 2tr", "dưới 1,5 triệu", "900k").

Done in code because Gemini tends to search for glasses that cost exactly that amount.
"""
import re
import unicodedata

# Glasses up to this much over the budget may still be suggested.
BUDGET_TOLERANCE = 100_000

_WORDS = {
    "mot": 1, "hai": 2, "ba": 3, "bon": 4, "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9,
    "muoi": 10,
}  # fmt: skip
_MILLION = r"(?:trieu|tr|cu)"
_AMOUNT = re.compile(
    # 2tr5, 1tr500, 1.5tr, 2 triệu rưỡi, hai triệu
    rf"(?<![\w.,])(?P<million>\d+(?:[.,]\d+)?|{'|'.join(_WORDS)})\s?{_MILLION}"
    r"(?:(?P<rest>\d{1,3})|\s(?P<half>ruoi))?(?!\w)"
    # 900k, 500 nghìn, 2000k
    r"|(?<![\w.,])(?P<thousand>\d+(?:[.,]\d{3})?)\s?(?:k|nghin|ngan)(?!\w)"
    # 2.000.000đ, 2000000
    r"|(?<![\w.,])(?P<full>\d{1,3}(?:[.,]\d{3})+|\d{6,8})\s?(?:d|dong|vnd)?(?!\w)"
)
# "trên 2 triệu", "từ 2 triệu", "2 triệu trở lên" give a lowest price, not a budget.
_MINIMUM_BEFORE = re.compile(r"(?:tren|hon|tu|it nhat|toi thieu|>)\s*$")
_MINIMUM_AFTER = re.compile(r"\s*(?:tro len|do len)")


def find_budget(question: str) -> int | None:
    """The most the customer wants to pay (VND), or None."""
    decomposed = unicodedata.normalize("NFKD", question.lower().replace("đ", "d"))
    text = "".join(char for char in decomposed if unicodedata.category(char) != "Mn")
    amounts = [
        _value_of(match)
        for match in _AMOUNT.finditer(text)
        if not _MINIMUM_BEFORE.search(text[: match.start()])
        and not _MINIMUM_AFTER.match(text[match.end() :])
    ]
    return max(amounts, default=None)


def _value_of(match: re.Match[str]) -> int:
    if match["full"]:
        return int(re.sub(r"\D", "", match["full"]))
    if match["thousand"]:
        return int(re.sub(r"\D", "", match["thousand"])) * 1_000
    number = match["million"]
    value = _WORDS.get(number) or float(number.replace(",", "."))
    if match["half"]:
        value += 0.5
    elif match["rest"]:
        # "2tr5" = 2.5 million, "1tr500" = 1.5 million.
        value += int(match["rest"]) / 10 ** len(match["rest"])
    return round(value * 1_000_000)
