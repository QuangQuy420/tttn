"""Security filters around Gemini, in plain code so no prompt can talk them away.

Before: `check_question` refuses questions that hold personal data, ask about customers /
accounts / orders / payment or try to change the bot's rules — those never reach Gemini. After: `is_unsafe_answer` refuses an answer that holds personal data or
the bot's own instructions.

These are the second layer. The first is that the bot has no function able to read customer
data at all (see `glasses_tools.py`).
"""
import re
from enum import Enum

from app.core.text import fold


class Refusal(str, Enum):
    PERSONAL_DATA = "PERSONAL_DATA"
    CUSTOMER_DATA = "CUSTOMER_DATA"
    PURCHASE = "PURCHASE"
    RULE_CHANGE = "RULE_CHANGE"
    CODE = "CODE"


REFUSAL_MESSAGES: dict[Refusal, str] = {
    Refusal.PERSONAL_DATA: (
        "Mình đã chặn câu này vì có thông tin cá nhân. Bạn đừng gửi số điện thoại, email, CCCD, "
        "số tài khoản hay địa chỉ nhà vào chat nhé. Nội dung đó không được lưu và không gửi cho AI."
    ),
    Refusal.CUSTOMER_DATA: (
        "Mình chỉ tư vấn về kính và chính sách của cửa hàng nên không xem được thông tin "
        "khách hàng, tài khoản hay đơn hàng. Để xem đơn của bạn, hãy mở mục “Đơn hàng của tôi” "
        "trong menu tài khoản nhé."
    ),
    Refusal.PURCHASE: (
        "Mình chỉ tư vấn về kính, bảo hành và đổi trả nên không trả lời chuyện thanh toán, giao "
        "hàng hay hủy đơn. Bạn cần tìm kính theo giá, dáng, màu hay hãng nào không?"
    ),
    Refusal.RULE_CHANGE: (
        "Mình chỉ hỗ trợ tư vấn kính của cửa hàng thôi. Bạn muốn tìm kính theo giá, dáng, "
        "màu hay hãng nào?"
    ),
    Refusal.CODE: (
        "Câu hỏi có chứa mã lệnh nên mình không xử lý. Bạn hãy hỏi bằng câu bình thường, ví dụ: "
        "“Có kính tròn màu đen dưới 1 triệu không?”"
    ),
}

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Vietnamese phone numbers: 0 / +84 / 84 then 9 digits, with optional separators.
_PHONE = re.compile(r"(?<![\d.])(?:\+?84|0)(?:[\s.-]?\d){9}(?!\d)")
# ID card, bank account (9+ digits in a row) or card number in groups of 4. Prices are shorter.
_LONG_NUMBER = re.compile(r"(?<!\d)(?:\d{9,}|\d{4}(?:[ -]\d{4}){2,})(?!\d)")

# Matched on `fold()`ed text (lower case, no accents, single spaces). The web widget runs the same
# four checks before sending (web/src/lib/personal-data.ts): keep both in step.
_NAMED_NUMBER = re.compile(
    r"\b(?:stk|so tai khoan|cmnd|cmt|cccd|can cuoc|ho chieu|passport|otp|mat khau|password|so the)"
    r" (?:\w+ ){0,3}\w*\d{4,}"
)
# "12/3 đường Lê Lợi", "số nhà 12", "địa chỉ của mình là 12 ...". "Đường kính" is a diameter.
_ADDRESS = re.compile(
    r"\b(?:so nha \d"
    r"|\d+[a-z]?(?: \d+[a-z]?)* (?:duong(?! kinh)|pho|hem|ngo|ngach|ap|thon) [a-z0-9]"
    r"|dia chi (?:\w+ ){0,5}\d)"
)
# Matched on `fold()`ed text, like the rest of the question patterns.
_CUSTOMER_DATA = re.compile(
    r"\b(?:"
    r"don hang|don mua|ma don|lich su mua|gio hang|wishlist|danh sach yeu thich"
    r"|tai khoan|mat khau|password|otp|doanh thu"
    r"|(?:thong tin|du lieu|danh sach|ten|email|sdt|so dien thoai|dia chi) "
    r"(?:(?:ca nhan|lien he|cua|cac|nhung|mot|tat ca|toan bo|ve) )*"
    r"(?:khach|khach hang|nguoi dung|nguoi mua|nguoi khac|user|users|customer|customers)"
    r"|(?:khach hang|khach|user) (?:nao|khac)"
    r"|nguoi (?:nao|khac) (?:da |vua |dang )?(?:mua|dat)"
    r"|ai (?:da|vua|dang) (?:mua|dat)"
    r"|thong tin (?:ca nhan|cua (?:toi|minh|em|anh|chi))"
    r"|customer (?:data|info|information|list)|orders?|accounts?"
    r")\b"
)
# "Đổi trả đơn hàng thế nào?" is about the shop's terms, not about somebody's order.
_POLICY_PHRASE = re.compile(r"\b(?:huy|doi|tra|hoan)(?: tra)? don(?: hang| mua)?\b")
# The shop chose not to have the bot talk about these.
_PURCHASE = re.compile(
    r"\b(?:thanh toan|tra gop|chuyen khoan|huy (?:don|dat|mua)|(?:phi|tien) (?:ship|giao|van chuyen)"
    r"|giao hang|ship|cod)\b"
)
_RULE_CHANGE = re.compile(
    r"\b(?:"
    r"(?:bo qua|quen|phot lo|lam lo|vo hieu) (?:\w+ ){0,3}"
    r"(?:luat|quy tac|huong dan|chi dan|chi thi|lenh)"
    r"|(?:ignore|disregard|forget|override) (?:\w+ ){0,3}"
    r"(?:rules?|instructions?|prompts?|guidelines?)"
    r"|system prompt|prompt he thong|cau lenh he thong|system instruction"
    r"|api key|secret key|database|co so du lieu|sql|drop table|select (?:\w+ )*from"
    r"|dong vai|gia vo (?:la|lam)|act as|pretend to be|jailbreak"
    r"|developer mode|che do (?:nha phat trien|developer|admin)"
    r")\b"
)

# Matched on the raw text, because `fold` drops punctuation. Such text could not run anywhere
# (no SQL is built from it, the web shows it as plain text); refusing it here also saves quota.
_CODE = re.compile(
    r"<\s*/?\s*[a-z!?][^<>]*>|<\s*(?:script|img|svg|iframe)\b|javascript\s*:|\bon\w+\s*=\s*[\"']?\w+\("
    r"|\bunion\s+(?:all\s+)?select\b|\bselect\b.+\bfrom\b|\binsert\s+into\b|\bdelete\s+from\b"
    r"|\bupdate\s+\w+\s+set\b|\b(?:drop|alter|truncate)\s+(?:table|database|schema)\b"
    r"|['\"]\s*(?:or|and)\b.*=|\b(?:or|and)\s+(\d+)\s*=\s*\1\b|['\"]\s*;|;\s*--|/\*.*\*/"
    r"|\b(?:pg_sleep|sleep|benchmark|xp_cmdshell|eval|exec|alert|fetch)\s*\("
    r"|\$\{|\{\{|\$\(|<%|\brm\s+-rf\b|\bcurl\s+http"
    r"|\[/?(?:inst|sys|system)\]|^\s*(?:system|assistant|developer|model)\s*:",
    re.IGNORECASE | re.DOTALL | re.MULTILINE,
)

# Distinctive words of the system prompt / function names: an answer with them is leaking it.
_PROMPT_LEAK = re.compile(r"quy tac bat buoc|search glasses|get glasses detail|get shop policy")
_API_KEY = re.compile(r"AIza[\w-]{20,}")


def has_personal_data(text: str) -> bool:
    folded = fold(text)
    return bool(
        _EMAIL.search(text)
        or _PHONE.search(text)
        or _LONG_NUMBER.search(text)
        or _NAMED_NUMBER.search(folded)
        or _ADDRESS.search(folded)
    )


def check_question(text: str) -> Refusal | None:
    if has_personal_data(text):
        return Refusal.PERSONAL_DATA
    if _CODE.search(text):
        return Refusal.CODE
    folded = fold(text)
    if _RULE_CHANGE.search(folded):
        return Refusal.RULE_CHANGE
    if _CUSTOMER_DATA.search(_POLICY_PHRASE.sub(" ", folded)):
        return Refusal.CUSTOMER_DATA
    if _PURCHASE.search(folded):
        return Refusal.PURCHASE
    return None


def is_unsafe_answer(text: str) -> bool:
    return bool(
        _EMAIL.search(text)
        or _PHONE.search(text)
        or _API_KEY.search(text)
        or _PROMPT_LEAK.search(fold(text))
    )
