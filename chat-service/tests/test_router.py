import uuid
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.chat_repository import DayUsage, UserUsage, get_chat_repository
from app.repositories.gemini_client import get_gemini_client
from app.repositories.product_client import get_product_client
from tests.conftest import (
    FakeChatRepository,
    FakeGeminiClient,
    FakeProductClient,
    call_reply,
    text_reply,
)

HEADERS = {"X-Internal-Key": "test-internal-key", "X-User-Id": str(uuid.uuid4())}


@pytest.fixture
def repository():
    return FakeChatRepository()


@pytest.fixture
def client(repository):
    gemini = FakeGeminiClient(
        call_reply("search_glasses", {}), text_reply("Luna Round [[RD-1]]")
    )
    app.dependency_overrides[get_chat_repository] = lambda: repository
    app.dependency_overrides[get_product_client] = lambda: FakeProductClient()
    app.dependency_overrides[get_gemini_client] = lambda: gemini
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_send_message_and_read_it_back(client):
    response = client.post("/chat/messages", json={"message": "Kính tròn?"}, headers=HEADERS)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["answer"]["products"][0]["slug"] == "luna-round"

    latest = client.get("/chat/conversations/latest", headers=HEADERS).json()["data"]
    assert latest["conversationId"] == data["conversationId"]
    assert len(latest["messages"]) == 2


@pytest.mark.parametrize(
    "path",
    ["/chat/conversations/latest", "/admin/usage", "/admin/usage/users?date=2026-12-20"],
)
def test_internal_key_is_required(client, path):
    assert client.get(path, headers={"X-User-Id": HEADERS["X-User-Id"]}).status_code == 403


def test_user_id_is_required(client):
    headers = {"X-Internal-Key": HEADERS["X-Internal-Key"]}
    response = client.post("/chat/messages", json={"message": "Chào"}, headers=headers)
    assert response.status_code == 400


@pytest.mark.parametrize("message", ["", "a" * 501])
def test_message_length(client, message):
    response = client.post("/chat/messages", json={"message": message}, headers=HEADERS)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_usage_fills_empty_days_and_estimates_the_cost(client, repository):
    async def usage_by_day(start, end):
        return [DayUsage(date(2026, 12, 2), 4, 1, 0, 6, 1_000_000, 100_000)]

    repository.usage_by_day = usage_by_day
    response = client.get("/admin/usage?from=2026-12-01&to=2026-12-03", headers=HEADERS)

    data = response.json()["data"]
    assert (data["from"], data["to"]) == ("2026-12-01", "2026-12-03")
    assert [day["questions"] for day in data["days"]] == [0, 4, 0]
    assert data["totals"]["inputTokens"] == 1_000_000
    assert data["estimatedCostUsd"] == 0.4


@pytest.mark.parametrize("query", ["from=2026-12-03&to=2026-12-01", "from=2026-01-01&to=2026-12-01"])
def test_usage_range_is_checked(client, query):
    assert client.get(f"/admin/usage?{query}", headers=HEADERS).status_code == 400


def test_usage_by_user_covers_one_vietnam_day(client, repository):
    user_id = uuid.uuid4()
    asked = {}

    async def usage_by_user(start, end, limit):
        asked.update(start=start.isoformat(), end=end.isoformat(), limit=limit)
        return [UserUsage(user_id, 5, 2, 0, 4, 900, 80)]

    repository.usage_by_user = usage_by_user
    response = client.get("/admin/usage/users?date=2026-12-20", headers=HEADERS)

    assert asked == {
        "start": "2026-12-20T00:00:00+07:00",
        "end": "2026-12-21T00:00:00+07:00",
        "limit": 100,
    }
    user = response.json()["data"]["users"][0]
    assert (user["userId"], user["questions"], user["blocked"]) == (str(user_id), 5, 2)


@pytest.mark.parametrize("query", ["", "?date=abc"])
def test_usage_by_user_needs_a_day(client, query):
    assert client.get(f"/admin/usage/users{query}", headers=HEADERS).status_code == 400
