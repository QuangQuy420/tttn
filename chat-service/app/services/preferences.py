"""Short memory of what a customer likes, so old chat does not have to be sent to Gemini again.

Read from the question with plain rules (no extra Gemini call). Only fixed values can come out:
a frame shape code, a color or brand of the catalog, an amount. So neither personal data nor an
injected instruction can be remembered.
"""
import re
from typing import Any

from app.core.text import fold
from app.repositories.product_client import Glasses
from app.services.glasses_tools import FRAME_SHAPE_LABELS

MAX_VALUES = 3

# "Gọng tròn" / "kính tròn", but not "mặt tròn": that is the customer's face.
_SHAPE = r"\b(?:gong|kinh|dang)(?: (?:gong|kinh|mat kinh))? "
_SHAPES: dict[str, re.Pattern[str]] = {
    "ROUND": re.compile(_SHAPE + r"tron\b"),
    "SQUARE": re.compile(_SHAPE + r"vuong\b"),
    "OVAL": re.compile(_SHAPE + r"(?:oval|bau duc)\b"),
    "RECTANGLE": re.compile(_SHAPE + r"chu nhat\b"),
    "CAT_EYE": re.compile(r"\b(?:mat meo|cat eye)\b"),
    "AVIATOR": re.compile(r"\b(?:phi cong|aviator)\b"),
    "WAYFARER": re.compile(r"\bwayfarer\b"),
    "RIMLESS": re.compile(r"\b(?:khong vien|rimless)\b"),
}
# "màu đen", "kính đen", "gọng vuông đen".
_COLOR_PREFIX = r"(?:mau|gong|kinh|vuong|tron) "
# "không thích gọng tròn", "đừng lấy màu đen": the 4 words before say no.
_NEGATION = re.compile(r"\b(?:khong|dung|ghet|chan|tru|ko)\b(?: \w+){0,3} ?$")


def extract_preferences(
    question: str, budget: int | None, catalog: list[Glasses]
) -> dict[str, Any]:
    text = fold(question)
    found: dict[str, Any] = {}
    shapes = [code for code, pattern in _SHAPES.items() if _wants(text, pattern)]
    colors = _wanted_values(text, {color for item in catalog for color in item.colors}, _COLOR_PREFIX)
    brands = _wanted_values(text, {item.brand for item in catalog})
    for key, values in (("shapes", shapes), ("colors", colors), ("brands", brands)):
        if values:
            found[key] = values[:MAX_VALUES]
    if budget is not None:
        found["budget"] = budget
    return found


def merge_preferences(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Newest first, at most `MAX_VALUES` of each kind."""
    merged = {**old, **new}
    for key in ("shapes", "colors", "brands"):
        values = list(dict.fromkeys([*new.get(key, []), *old.get(key, [])]))[:MAX_VALUES]
        if values:
            merged[key] = values
    return merged


def describe_preferences(preferences: dict[str, Any]) -> str:
    """One short line for the system prompt (about 50 tokens), or an empty string."""
    parts = []
    if shapes := preferences.get("shapes"):
        parts.append("dáng " + ", ".join(FRAME_SHAPE_LABELS[code] for code in shapes))
    if colors := preferences.get("colors"):
        parts.append("màu " + ", ".join(colors))
    if brands := preferences.get("brands"):
        parts.append("hãng " + ", ".join(brands))
    if budget := preferences.get("budget"):
        parts.append("ngân sách " + f"{budget:,}đ".replace(",", "."))
    return "; ".join(parts)


def _wants(text: str, pattern: re.Pattern[str]) -> bool:
    return any(not _NEGATION.search(text[: match.start()]) for match in pattern.finditer(text))


def _wanted_values(text: str, values: set[str], prefix: str = "") -> list[str]:
    """`prefix` is optional for a name of two words ("xanh navy"), because one word alone ("bạc")
    can mean something else."""
    wanted = []
    for value in sorted(values):
        folded = fold(value)
        before = "" if " " in folded else prefix
        if _wants(text, re.compile(rf"\b{before}{re.escape(folded)}\b")):
            wanted.append(value)
    return wanted
