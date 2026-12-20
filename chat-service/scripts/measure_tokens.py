"""Measures Gemini tokens on one fixed set of ordinary customer questions (two conversations, so
the cost of the chat history counts too) and prints a Markdown table.

    docker compose exec -T chat-service python -m scripts.measure_tokens

Run it before and after a change of the prompt, the tools or the history. Nothing is saved to the
database; it uses about 25 calls of the free daily quota.
"""
import asyncio
import sys
import uuid

from app.core.config import get_settings
from app.core.errors import ChatError
from app.db.models import ChatConversation, ChatMessage, ChatStatus
from app.repositories.gemini_client import get_gemini_client
from app.repositories.product_client import get_product_client
from app.services.chat_service import ChatService

# The free tier allows 15 calls a minute.
PAUSE_SECONDS = 10
CONVERSATIONS = (
    (
        "Mình muốn tìm gọng tròn màu đen",
        "Có mẫu nào rẻ hơn không?",
        "Mẫu đầu tiên còn hàng không?",
        "Mặt mình vuông thì hợp gọng nào?",
        "Mình có 2tr thì mua được kính nào?",
        "Chính sách bảo hành thế nào?",
        "Mua rồi đổi ý có trả lại được không?",
    ),
    (
        "Kính Gucci nào rẻ nhất shop?",
        "Mẫu đó có những màu gì?",
        "Giá kính nào 900k",
        "Thanh toán bằng cách nào?",
        "Mình muốn hủy đơn hàng thì làm sao?",
    ),
)


class _MemoryRepository:
    def __init__(self) -> None:
        self.messages: list[ChatMessage] = []
        self.preferences: dict = {}

    async def get_conversation(self, user_id, conversation_id) -> ChatConversation:
        return ChatConversation(id=conversation_id, user_id=user_id)

    async def list_messages(self, conversation_id, limit, only_ok=False) -> list[ChatMessage]:
        return [m for m in self.messages if not only_ok or m.status == ChatStatus.OK][-limit:]

    async def count_questions_since(self, user_id, since) -> int:
        return 0

    async def save_turn(self, user_id, conversation_id, turn) -> None:
        self.messages.extend(turn)

    async def get_preferences(self, user_id, since) -> dict:
        return self.preferences

    async def save_preferences(self, user_id, data, now) -> None:
        self.preferences = data


async def main() -> int:
    rows: list[ChatMessage] = []
    failed = 0
    print("| Câu hỏi | Lượt gọi | Token gửi | Token trả | Trả lời |\n|---|---|---|---|---|")
    for questions in CONVERSATIONS:
        repository = _MemoryRepository()
        service = ChatService(
            get_settings(), repository, get_product_client(), get_gemini_client()
        )
        user_id, conversation_id = uuid.uuid4(), uuid.uuid4()
        for question in questions:
            try:
                await service.ask(user_id, conversation_id, question)
            except ChatError as error:
                failed += 1
                print(f"| {question} | | | | LỖI {error.code} |")
                continue
            finally:
                await asyncio.sleep(PAUSE_SECONDS)
            answer = repository.messages[-1]
            rows.append(answer)
            print(
                f"| {question} | {answer.gemini_calls} | {answer.prompt_tokens} "
                f"| {answer.output_tokens} | {' '.join(answer.content.split())} |"
            )
    calls = sum(row.gemini_calls for row in rows)
    if not calls:
        return 1
    sent = sum(row.prompt_tokens for row in rows)
    received = sum(row.output_tokens for row in rows)
    print(
        f"\nTrung bình mỗi câu: gửi {sent / len(rows):.0f}, trả {received / len(rows):.0f}. "
        f"Mỗi lượt gọi: gửi {sent / calls:.0f}. Tổng {len(rows)} câu, {calls} lượt gọi, "
        f"{failed} lỗi."
    )
    return 1 if failed else 0


if __name__ == "__main__":
    # A Windows console is not UTF-8 by default.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(asyncio.run(main()))
