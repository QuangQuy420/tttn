"""Vietnamese text helpers shared by the guard and the product search."""
import re
import unicodedata

_NOT_WORD = re.compile(r"[^a-z0-9]+")


def fold(text: str) -> str:
    """Lower case, no accents, every run of other characters becomes one space —
    `"Đơn-HÀNG  của tôi"` → `"don hang cua toi"`. NFKD also undoes full-width letters, and
    zero-width characters are dropped, so they cannot hide a blocked word."""
    decomposed = unicodedata.normalize("NFKD", text.lower().replace("đ", "d"))
    kept = "".join(
        char for char in decomposed if unicodedata.category(char) not in ("Mn", "Cf")
    )
    return _NOT_WORD.sub(" ", kept).strip()


def clean_input(text: str) -> str:
    """User text without control, zero-width and other invisible characters (line breaks stay).
    They only serve to hide words from the filters, and Postgres refuses a NUL in text."""
    return "".join(
        char for char in text if char == "\n" or unicodedata.category(char)[0] != "C"
    ).strip()
