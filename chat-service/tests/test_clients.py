"""The two HTTP clients against a fake transport."""
import asyncio
import json

import httpx
import pytest
from pydantic import SecretStr

from app.repositories import gemini_client as gemini_module
from app.repositories.gemini_client import (
    GeminiError,
    GeminiKeyError,
    GeminiQuotaError,
    HttpxGeminiClient,
)
from app.repositories.product_client import HttpxProductClient, ProductServiceError

PRODUCT = {
    "id": "p1",
    "sku": "EB-1",
    "name": "Halden",
    "slug": "halden",
    "description": "secret-description",
    "frameShape": "ROUND",
    "basePrice": 590000,
    "brand": {"id": "b1", "name": "EyeBuyDirect", "logoUrl": None},
    "variants": [{"color": "Bạc", "size": "M", "extraPrice": 100000}],
    "images": [
        {"imageUrl": "/a.png", "isThumbnail": False},
        {"imageUrl": "/b.png", "isThumbnail": True},
    ],
}


@pytest.fixture
def transport(monkeypatch):
    """Routes every `httpx.AsyncClient` to `handler` and records the requests."""
    requests: list[httpx.Request] = []

    def install(handler):
        def record(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return handler(request)

        original = httpx.AsyncClient.__init__

        def init(self, **kwargs):
            original(self, **{**kwargs, "transport": httpx.MockTransport(record)})

        monkeypatch.setattr(httpx.AsyncClient, "__init__", init)
        return requests

    return install


def generate(settings):
    settings.GEMINI_API_KEY = SecretStr("secret-key")
    contents = [{"role": "user", "parts": [{"text": "hi"}]}]
    return asyncio.run(HttpxGeminiClient(settings).generate("rules", contents, [{"name": "f"}]))


def test_gemini_request_and_usage(settings, transport):
    requests = transport(
        lambda request: httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "role": "model",
                            "parts": [
                                {"text": "nghĩ", "thought": True},
                                {"text": "Chào"},
                                {"functionCall": {"name": "f", "args": {"a": 1}, "id": "c1"}},
                            ],
                        }
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 3,
                    "thoughtsTokenCount": 2,
                },
            },
        )
    )

    reply = generate(settings)

    assert reply.text == "Chào"
    assert (reply.function_calls[0].name, reply.function_calls[0].id) == ("f", "c1")
    assert (reply.prompt_tokens, reply.output_tokens) == (10, 5)
    assert requests[0].headers["x-goog-api-key"] == "secret-key"
    assert "secret-key" not in str(requests[0].url)
    body = json.loads(requests[0].content)
    assert body["systemInstruction"]["parts"][0]["text"] == "rules"
    assert body["tools"] == [{"functionDeclarations": [{"name": "f"}]}]


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (429, {"error": {"status": "RESOURCE_EXHAUSTED"}}, GeminiQuotaError),
        (403, {}, GeminiKeyError),
        (400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}, GeminiKeyError),
        (400, {"error": {"status": "INVALID_ARGUMENT"}}, GeminiError),
    ],
)
def test_gemini_errors(settings, transport, status, body, error):
    transport(lambda request: httpx.Response(status, json=body))
    with pytest.raises(error):
        generate(settings)


def test_gemini_503_is_retried_once(settings, transport, monkeypatch):
    monkeypatch.setattr(gemini_module, "_RETRY_DELAY_SECONDS", 0)
    requests = transport(lambda request: httpx.Response(503, json={}))
    with pytest.raises(GeminiError):
        generate(settings)
    assert len(requests) == 2


def test_blocked_prompt_gives_an_empty_answer(settings, transport):
    transport(
        lambda request: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})
    )
    assert generate(settings).text == ""


def test_catalog_is_cached_and_stock_comes_from_the_detail_call(settings, transport):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/products":
            return httpx.Response(200, json={"data": [PRODUCT], "meta": {"totalPages": 1}})
        detail = {**PRODUCT, "variants": [{**PRODUCT["variants"][0], "stock": 7}]}
        return httpx.Response(200, json={"data": detail})

    requests = transport(handler)

    async def scenario():
        client = HttpxProductClient(settings)
        catalog = await client.list_catalog()
        await client.list_catalog()
        return catalog, await client.with_stock(catalog)

    catalog, live = asyncio.run(scenario())

    assert [request.url.path for request in requests] == ["/products", "/products/p1"]
    assert all(request.method == "GET" for request in requests)
    assert catalog[0].stock is None
    assert live[0].stock == 7
    assert live[0].variants[0].price == 690000
    assert live[0].thumbnail_url == "/b.png"


def test_catalog_failure(settings, transport):
    transport(lambda request: httpx.Response(500))
    with pytest.raises(ProductServiceError):
        asyncio.run(HttpxProductClient(settings).list_catalog())
