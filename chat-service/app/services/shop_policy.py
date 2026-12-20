"""The shop's own warranty and return policy (`app/data/shop_policy.json`).

Static text written by the shop, not the manufacturers' terms. To change a term, edit the JSON.
"""
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.core.text import fold

UNKNOWN_TERM_MESSAGE = (
    "Mình chưa chắc về thời hạn này nên không dám nói sai. Bạn hỏi lại giúp mình, ví dụ "
    "“Chính sách bảo hành của cửa hàng là gì?”, để mình tra đúng nhé."
)

_ANSWER_STYLE = (
    "Một câu mở đầu nói đây là chính sách chung của cửa hàng, áp dụng cho mọi hãng, không phải "
    "của hãng. Sau đó mỗi ý một dòng bắt đầu bằng \"- \", dưới 15 từ, tối đa 6 dòng, chỉ nêu ý "
    "khách hỏi. Giữ đúng thời hạn và điều kiện, không thêm điều khoản. Điều gì không ghi ở đây "
    "thì nói là chưa có thông tin."
)

_POLICY_FILE = Path(__file__).parents[1] / "data" / "shop_policy.json"
_DURATION = re.compile(r"(\d+)\s*(ngày|tuần|tháng|năm)(?!\w)", re.IGNORECASE)
_DAYS = {"ngày": 1, "tuần": 7, "tháng": 30, "năm": 360}
_QUESTION = re.compile(
    r"\b(?:chinh sach|bao hanh|doi tra|tra lai|tra hang|hoan tien)\b"
)


def is_policy_question(question: str) -> bool:
    return bool(_QUESTION.search(fold(question)))


@lru_cache
def load_policy() -> dict[str, Any]:
    """One policy for every brand."""
    return json.loads(_POLICY_FILE.read_text(encoding="utf-8"))["chinh_sach"]


def policy_for_gemini() -> dict[str, Any]:
    """The policy with how to present it, so the general prompt stays short."""
    return {"cach_tra_loi": _ANSWER_STYLE, **load_policy()}


def durations_in(text: str) -> set[int]:
    """Every "6 tháng" / "7 ngày" / "2 năm" in days, so "24 tháng" equals "2 năm"."""
    return {int(count) * _DAYS[unit.lower()] for count, unit in _DURATION.findall(text)}
