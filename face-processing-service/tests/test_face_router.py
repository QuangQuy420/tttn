"""Router tests for the shared response envelope: `GET /analyses` pagination (AC3) and
the error envelope on a 404 (AC2); plan 08: the new history fields, the head-pose 400 and
`/internal/users/{userId}/latest-analysis`; plan 2026-12-19 (stop storing face images): no photo
upload, no `imageUrl`, no storage call on delete.

No real DB or MinIO — `get_face_analysis_service` is overridden with a real
`FaceAnalysisService` built on in-memory fakes.
"""
import datetime as dt
import io
import os
import uuid
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from botocore.exceptions import EndpointConnectionError
from fastapi.testclient import TestClient
from PIL import Image

from app.db.models import FaceShape
from app.main import app
from app.schemas.face import FaceMeasurements, FaceQuality
from app.services import face_analysis_service
from app.services.face_analysis_service import FaceAnalysisService, get_face_analysis_service
from app.services.face_classifier import ClassificationResult, RuleBasedClassifier
from app.services.face_shape_service import FaceAnalysisOutcome, FacePoseError

USER_ID = uuid.uuid4()

_MEASUREMENTS = {
    "face_length": 0.4,
    "forehead_width": 0.3,
    "cheekbone_width": 0.35,
    "jaw_width": 0.3,
    "length_to_width_ratio": 1.1,
    "cheekbone_to_jaw_ratio": 0.85,
    "forehead_to_jaw_ratio": 1.0,
}


def _row(user_id: uuid.UUID) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        user_id=user_id,
        face_shape=FaceShape.OVAL,
        measurements=_MEASUREMENTS,
        confidence=0.8,
        created_at=dt.datetime(2026, 9, 30, 10, 0, tzinfo=dt.timezone.utc),
        probabilities={"OVAL": 0.7, "ROUND": 0.1, "SQUARE": 0.05, "HEART": 0.05, "DIAMOND": 0.05, "OBLONG": 0.05},
        method="ml",
        model_version="v2-full-real-20261005-svm",
    )


class FakeFaceAnalysisRepository:
    """In-memory repo; rows are kept newest first."""

    def __init__(self, rows: list[SimpleNamespace]) -> None:
        self.rows = rows

    async def list_by_user(self, user_id: uuid.UUID, offset: int, limit: int):
        mine = [r for r in self.rows if r.user_id == user_id]
        return mine[offset : offset + limit]

    async def count_by_user(self, user_id: uuid.UUID) -> int:
        return sum(1 for r in self.rows if r.user_id == user_id)

    async def get_latest_by_user(self, user_id: uuid.UUID):
        return next((r for r in self.rows if r.user_id == user_id), None)

    async def get_by_id(self, id: uuid.UUID):
        return next((r for r in self.rows if r.id == id), None)

    async def delete(self, id: uuid.UUID, user_id: uuid.UUID) -> None:
        self.rows = [r for r in self.rows if r.id != id]


class FakeImageStorage:
    """Behaves like MinIO being down (AC5): every call is recorded, then fails. The service
    keeps it injected but must never call it (plan 2026-12-19)."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def _down(self, method: str):
        self.calls.append(method)
        raise EndpointConnectionError(endpoint_url="http://minio:9000")

    def upload(self, key: str, data: bytes, content_type: str) -> None:
        self._down("upload")

    def get_presigned_url(self, key: str) -> str:
        return self._down("get_presigned_url")

    def delete(self, key: str) -> None:
        self._down("delete")


def _image_bytes(width: int, height: int, fmt: str = "JPEG", mode: str = "RGB") -> bytes:
    """A real (tiny or header-large) image so the router's pixel check can read its header."""
    buffer = io.BytesIO()
    Image.new(mode, (width, height)).save(buffer, format=fmt)
    return buffer.getvalue()


@pytest.fixture
def rows() -> list[SimpleNamespace]:
    return [_row(USER_ID) for _ in range(3)]


@pytest.fixture
def storage() -> FakeImageStorage:
    return FakeImageStorage()


@pytest.fixture
def repo(rows: list[SimpleNamespace]) -> FakeFaceAnalysisRepository:
    return FakeFaceAnalysisRepository(rows)


@pytest.fixture
def client(storage: FakeImageStorage, repo: FakeFaceAnalysisRepository) -> Iterator[TestClient]:
    service = FaceAnalysisService(storage, repo, RuleBasedClassifier(), 25.0)
    app.dependency_overrides[get_face_analysis_service] = lambda: service
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_list_analyses_returns_requested_page_with_meta(
    client: TestClient, rows: list[SimpleNamespace]
) -> None:
    response = client.get(
        "/analyses", params={"page": 2, "limit": 1}, headers={"X-User-Id": str(USER_ID)}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert [item["id"] for item in body["data"]] == [str(rows[1].id)]
    assert body["meta"] == {"page": 2, "limit": 1, "total": 3, "totalPages": 3}


def test_list_analyses_returns_model_fields(client: TestClient) -> None:
    response = client.get("/analyses", headers={"X-User-Id": str(USER_ID)})

    item = response.json()["data"][0]
    assert item["method"] == "ml"
    assert item["modelVersion"] == "v2-full-real-20261005-svm"
    assert item["probabilities"]["OVAL"] == 0.7
    assert item["quality"] is None


def test_list_analyses_items_have_no_image_url_ac2_ac3(
    client: TestClient, storage: FakeImageStorage, rows: list[SimpleNamespace]
) -> None:
    response = client.get("/analyses", headers={"X-User-Id": str(USER_ID)})

    assert response.status_code == 200
    items = response.json()["data"]
    assert [item["id"] for item in items] == [str(r.id) for r in rows]
    assert all("imageUrl" not in item for item in items)
    assert storage.calls == []


def test_delete_analysis_returns_no_content_without_calling_storage_ac6(
    client: TestClient,
    storage: FakeImageStorage,
    repo: FakeFaceAnalysisRepository,
    rows: list[SimpleNamespace],
) -> None:
    target = rows[1].id

    response = client.delete(f"/analyses/{target}", headers={"X-User-Id": str(USER_ID)})

    assert response.status_code == 204
    assert target not in [r.id for r in repo.rows]
    assert storage.calls == []


def test_delete_unknown_analysis_returns_not_found_envelope(client: TestClient) -> None:
    response = client.delete(f"/analyses/{uuid.uuid4()}", headers={"X-User-Id": str(USER_ID)})

    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["message"] == "Không tìm thấy lịch sử phân tích."
    assert body["error"]["code"] == "NOT_FOUND"


class _PoseRejectingService:
    async def analyze_and_store(self, **kwargs):
        raise FacePoseError(
            "Khuôn mặt đang quay nghiêng quá nhiều — vui lòng nhìn thẳng vào camera và chụp lại."
        )


def test_analyze_turned_face_returns_bad_request_with_vietnamese_hint() -> None:
    app.dependency_overrides[get_face_analysis_service] = lambda: _PoseRejectingService()
    try:
        response = TestClient(app).post(
            "/analyze",
            files={"file": ("face.jpg", _image_bytes(8, 8), "image/jpeg")},
            headers={"X-User-Id": str(USER_ID)},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "nhìn thẳng vào camera" in body["message"]


class _MustNotBeCalledService:
    async def analyze_and_store(self, **kwargs):
        raise AssertionError("analyze_and_store must not run for an over-limit image")


def test_analyze_image_over_pixel_limit_returns_bad_request_ac48() -> None:
    # 6000 x 5000 = 30 MP > the 25 MP default; a 1-bit PNG keeps the upload tiny.
    big_png = _image_bytes(6000, 5000, fmt="PNG", mode="1")
    app.dependency_overrides[get_face_analysis_service] = lambda: _MustNotBeCalledService()
    try:
        response = TestClient(app).post(
            "/analyze",
            files={"file": ("big.png", big_png, "image/png")},
            headers={"X-User-Id": str(USER_ID)},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "BAD_REQUEST"
    assert body["message"] == "Ảnh quá lớn — kích thước tối đa cho phép là 25 triệu điểm ảnh."


def _fake_outcome(*args, **kwargs) -> FaceAnalysisOutcome:
    return FaceAnalysisOutcome(
        measurements=FaceMeasurements(**_MEASUREMENTS),
        result=ClassificationResult(
            face_shape=FaceShape.OVAL,
            confidence=0.8,
            probabilities={FaceShape.OVAL: 0.8, FaceShape.ROUND: 0.2},
            method="ml",
            model_version="v2-full-real-20261005-svm",
        ),
        quality=FaceQuality(yaw=1.0, pitch=2.0, roll=0.5),
    )


class _CreatingRepo(FakeFaceAnalysisRepository):
    """Records each `create(**kwargs)` and stores a row built from them, newest first."""

    def __init__(self, rows: list[SimpleNamespace]) -> None:
        super().__init__(rows)
        self.created: list[dict] = []

    async def create(self, **kwargs):
        self.created.append(kwargs)
        row = _row(kwargs["user_id"])
        self.rows.insert(0, row)
        return row


def test_analyze_persists_result_without_storing_photo_ac1_ac3_ac5(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(face_analysis_service, "analyze_face", _fake_outcome)
    storage = FakeImageStorage()
    repo = _CreatingRepo([])
    service = FaceAnalysisService(storage, repo, RuleBasedClassifier(), 25.0)
    app.dependency_overrides[get_face_analysis_service] = lambda: service
    try:
        response = TestClient(app).post(
            "/analyze",
            files={"file": ("face.jpg", _image_bytes(8, 8), "image/jpeg")},
            headers={"X-User-Id": str(USER_ID)},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["faceShape"] == "OVAL"
    assert "imageUrl" not in data
    assert storage.calls == []
    [created] = repo.created
    assert "s3_key" not in created
    assert created["user_id"] == USER_ID
    assert data["id"] == str(repo.rows[0].id)


_INTERNAL_KEY = {"X-Internal-Key": os.environ["INTERNAL_API_KEY"]}


def test_latest_analysis_returns_newest_row(
    client: TestClient, rows: list[SimpleNamespace]
) -> None:
    response = client.get(f"/internal/users/{USER_ID}/latest-analysis", headers=_INTERNAL_KEY)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["analysisId"] == str(rows[0].id)
    assert data["userId"] == str(USER_ID)
    assert data["faceShape"] == "OVAL"
    assert data["method"] == "ml"
    assert data["modelVersion"] == "v2-full-real-20261005-svm"
    assert data["probabilities"]["OVAL"] == 0.7


def test_latest_analysis_without_key_is_forbidden(client: TestClient) -> None:
    response = client.get(f"/internal/users/{USER_ID}/latest-analysis")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_latest_analysis_for_user_without_analyses_is_not_found(client: TestClient) -> None:
    response = client.get(f"/internal/users/{uuid.uuid4()}/latest-analysis", headers=_INTERNAL_KEY)

    assert response.status_code == 404
    assert response.json()["message"] == "Người dùng chưa có kết quả phân tích khuôn mặt."


def test_user_analysis_returns_owned_analysis_with_probabilities_ac7(
    client: TestClient, rows: list[SimpleNamespace]
) -> None:
    response = client.get(
        f"/internal/analyses/{rows[1].id}", params={"userId": str(USER_ID)}, headers=_INTERNAL_KEY
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["analysisId"] == str(rows[1].id)
    assert data["userId"] == str(USER_ID)
    assert data["faceShape"] == "OVAL"
    assert data["modelVersion"] == "v2-full-real-20261005-svm"
    assert data["probabilities"]["OVAL"] == 0.7


def test_user_analysis_owned_by_another_user_is_not_found(
    client: TestClient, rows: list[SimpleNamespace]
) -> None:
    response = client.get(
        f"/internal/analyses/{rows[0].id}",
        params={"userId": str(uuid.uuid4())},
        headers=_INTERNAL_KEY,
    )

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert body["message"] == "Không tìm thấy kết quả phân tích khuôn mặt."
