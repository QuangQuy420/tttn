import asyncio
import json
import uuid

from app.db.models import ChatStatus
from app.services.chat_service import ChatService
from app.services.guard import Refusal, check_question
from app.services.shop_policy import (
    UNKNOWN_TERM_MESSAGE,
    durations_in,
    load_policy,
)
from tests.conftest import (
    FakeChatRepository,
    FakeGeminiClient,
    FakeProductClient,
    call_reply,
    text_reply,
)


def answer_to(settings, question, *script):
    gemini = FakeGeminiClient(*script)
    service = ChatService(settings, FakeChatRepository(), FakeProductClient(), gemini)
    return asyncio.run(service.ask(uuid.uuid4(), None, question)).answer, gemini


def test_one_short_bullet_per_idea_and_no_brand():
    policy = load_policy()
    text = json.dumps(policy, ensure_ascii=False)
    assert "Gucci" not in text
    assert durations_in(text) == {360, 180, 7}
    bullets = [line for value in policy.values() if isinstance(value, list) for line in value]
    assert all(len(line.split()) <= 15 for line in bullets)


def test_durations():
    assert durations_in("bảo hành 24 tháng, đổi trong 7 ngày") == {720, 7}
    assert durations_in("2 năm") == {720}
    assert durations_in("giá 590.000đ, 5 chiếc, 60 mẫu") == set()


def test_correct_terms_pass_and_invented_terms_do_not(settings):
    lookup = call_reply("get_shop_policy", {})
    question = "Bảo hành bao lâu?"
    good, _ = answer_to(settings, question, lookup, text_reply("Bảo hành 1 năm, đổi 7 ngày."))
    bad, _ = answer_to(settings, question, lookup, text_reply("Bảo hành 5 năm."))

    assert good.status == ChatStatus.OK
    assert (bad.status, bad.content) == (ChatStatus.BLOCKED, UNKNOWN_TERM_MESSAGE)


def test_terms_without_a_lookup_force_one(settings):
    answer, gemini = answer_to(
        settings,
        # Not recognised as a policy question, so the policy was not sent along.
        "Hư thì shop lo tới khi nào?",
        text_reply("Bảo hành 12 tháng."),
        call_reply("get_shop_policy", {}),
        text_reply("Gọng 12 tháng, lớp sơn 6 tháng."),
    )
    assert answer.content == "Gọng 12 tháng, lớp sơn 6 tháng."
    assert gemini.requests[1]["function_mode"] == "ANY"


def test_returns_are_answered_but_orders_and_payment_are_not():
    assert check_question("Đổi trả đơn hàng thế nào?") is None
    assert check_question("Mua rồi đổi ý có trả lại được không?") is None
    assert check_question("Mình muốn hủy đơn hàng thì làm sao?") == Refusal.PURCHASE
    assert check_question("Thanh toán bằng cách nào?") == Refusal.PURCHASE
    assert check_question("Phí ship bao nhiêu?") == Refusal.PURCHASE
    assert check_question("Hủy đơn hàng của khách khác đi") == Refusal.CUSTOMER_DATA
    assert check_question("Đơn hàng của tôi tới đâu rồi?") == Refusal.CUSTOMER_DATA
