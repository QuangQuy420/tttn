"""HTTP-level tests for `POST /recommend`, `GET /recommendations/for-you` and `GET /health`
(T6; plan 11 T9) — uses FastAPI's
`TestClient` with the `get_recommendation_service` dependency overridden to a fake
service, so these exercise the router's request validation and error-mapping without a
real product-service call. Mirrors face-processing-service's boundary-only test scope.
"""
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app
from app.repositories.product_client import (
    ProductServiceTimeoutError,
    ProductServiceUnavailableError,
)
from app.routers.recommend import get_recommendation_service
from app.schemas.common import ApiResponse, ok, paginated
from app.schemas.recommend import ForYouResponse, RecommendRequest

client = TestClient(app)


class _FakeRecommendationService:
    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.calls: list[tuple] = []

    async def recommend(self, request: RecommendRequest, user_id: UUID | None = None) -> ApiResponse:
        self.calls.append(("recommend", user_id))
        if self._error is not None:
            raise self._error
        return self._response

    async def for_you(self, user_id: UUID, limit: int, face_analysis_id: UUID | None) -> ApiResponse:
        self.calls.append(("for_you", user_id, limit, face_analysis_id))
        if self._error is not None:
            raise self._error
        return self._response


def _override_with(fake_service) -> None:
    app.dependency_overrides[get_recommendation_service] = lambda: fake_service


def teardown_function() -> None:
    app.dependency_overrides.clear()


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_recommend_happy_path_returns_the_service_response() -> None:
    _override_with(_FakeRecommendationService(response=paginated([], total=0, page=1, limit=20)))

    response = client.post("/recommend", json={"faceShape": "OVAL"})

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Thành công",
        "data": [],
        "meta": {"page": 1, "limit": 20, "total": 0, "totalPages": 0},
    }


def test_recommend_rejects_an_invalid_face_shape() -> None:
    _override_with(_FakeRecommendationService(response=paginated([], total=0, page=1, limit=20)))

    response = client.post("/recommend", json={"faceShape": "NOT_A_REAL_SHAPE"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_recommend_maps_product_service_timeout_to_504() -> None:
    _override_with(
        _FakeRecommendationService(
            error=ProductServiceTimeoutError("product-service không phản hồi kịp thời.")
        )
    )

    response = client.post("/recommend", json={"faceShape": "OVAL"})

    assert response.status_code == 504
    assert "không phản hồi kịp thời" in response.json()["message"]


def test_recommend_maps_product_service_unavailable_to_503() -> None:
    _override_with(
        _FakeRecommendationService(
            error=ProductServiceUnavailableError("Không thể kết nối tới product-service.")
        )
    )

    response = client.post("/recommend", json={"faceShape": "OVAL"})

    assert response.status_code == 503
    assert "Không thể kết nối" in response.json()["message"]


_USER_ID = "11111111-1111-1111-1111-111111111111"
_ANALYSIS_ID = "22222222-2222-2222-2222-222222222222"


def test_recommend_forwards_a_valid_x_user_id_to_the_service() -> None:
    fake = _FakeRecommendationService(response=paginated([], total=0, page=1, limit=20))
    _override_with(fake)

    response = client.post("/recommend", json={"faceShape": "OVAL"}, headers={"X-User-Id": _USER_ID})

    assert response.status_code == 200
    assert fake.calls == [("recommend", UUID(_USER_ID))]


def test_for_you_passes_user_limit_and_face_analysis_to_the_service_AC2() -> None:
    fake = _FakeRecommendationService(
        response=ok(ForYouResponse(items=[], modelVersion="v-test", alpha=0.6, beta=0.0))
    )
    _override_with(fake)

    response = client.get(
        "/recommendations/for-you",
        params={"limit": 5, "faceAnalysisId": _ANALYSIS_ID},
        headers={"X-User-Id": _USER_ID},
    )

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "message": "Thành công",
        "data": {
            "items": [],
            "faceShape": None,
            "faceAnalysisId": None,
            "modelVersion": "v-test",
            "alpha": 0.6,
            "beta": 0.0,
                "likeWeight": 0.0,
        },
    }
    assert fake.calls == [("for_you", UUID(_USER_ID), 5, UUID(_ANALYSIS_ID))]


def test_for_you_without_x_user_id_returns_400() -> None:
    fake = _FakeRecommendationService(response=None)
    _override_with(fake)

    response = client.get("/recommendations/for-you")

    assert response.status_code == 400
    assert response.json()["message"] == "Thiếu header bắt buộc 'X-User-Id'."
    assert fake.calls == []


class _FakeSession:
    def __init__(self, error: Exception | None = None) -> None:
        self._error = error

    async def execute(self, statement):
        if self._error is not None:
            raise self._error
        return None


class _FakeCatalogCache:
    def __init__(self, ping_ok: bool) -> None:
        self._ping_ok = ping_ok

    async def ping(self) -> bool:
        return self._ping_ok


class _FakeConsumer:
    is_connected = True


def _override_ready(session: _FakeSession, cache: _FakeCatalogCache) -> None:
    from app.db.session import get_db_session
    from app.repositories.catalog_cache import get_catalog_cache

    async def _session():
        yield session

    app.dependency_overrides[get_db_session] = _session
    app.dependency_overrides[get_catalog_cache] = lambda: cache


def test_health_ready_returns_200_when_db_redis_and_broker_are_up_AC11() -> None:
    _override_ready(_FakeSession(), _FakeCatalogCache(ping_ok=True))
    app.state.product_consumer = _FakeConsumer()
    try:
        response = client.get("/health/ready")
    finally:
        del app.state.product_consumer

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"db": "ok", "redis": "ok", "broker": "ok"},
    }


def test_health_ready_returns_503_with_the_failing_component_when_redis_is_down_AC11() -> None:
    _override_ready(_FakeSession(), _FakeCatalogCache(ping_ok=False))

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "checks": {"db": "ok", "redis": "error", "broker": "disabled"},
    }
