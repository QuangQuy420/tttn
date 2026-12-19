"""Pydantic request/response DTOs for `POST /recommend` and `GET /recommendations/for-you`.

`FaceShape` and `FrameShape` mirror product-service's enums exactly (same 6/8 values,
same string casing) so requests/responses are directly comparable across services —
see `product-service/src/db/enums/face-shape.enum.ts` and
`product-service/src/db/enums/frame-shape.enum.ts`. Do not invent new values or rename
any of these (same convention `face-processing-service/app/db/models.py` already
follows for `FaceShape`).
"""
import enum

from pydantic import BaseModel, Field


class FaceShape(str, enum.Enum):
    ROUND = "ROUND"
    SQUARE = "SQUARE"
    OVAL = "OVAL"
    HEART = "HEART"
    DIAMOND = "DIAMOND"
    OBLONG = "OBLONG"


class FrameShape(str, enum.Enum):
    ROUND = "ROUND"
    SQUARE = "SQUARE"
    OVAL = "OVAL"
    CAT_EYE = "CAT_EYE"
    AVIATOR = "AVIATOR"
    RECTANGLE = "RECTANGLE"
    WAYFARER = "WAYFARER"
    RIMLESS = "RIMLESS"


class GenderTarget(str, enum.Enum):
    MALE = "MALE"
    FEMALE = "FEMALE"
    UNISEX = "UNISEX"


class RecommendRequest(BaseModel):
    """Request body for `POST /recommend`.

    Note: a `color` filter was deliberately deferred (plan scope decision) — color
    lives per-variant in product-service, one level deeper than what `GET /products`
    filters on today; don't add it here without also touching variant-level filtering.
    """

    faceShape: FaceShape
    genderTarget: GenderTarget | None = None
    minPrice: float | None = Field(default=None, gt=0)
    maxPrice: float | None = Field(default=None, gt=0)
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)


class ProductImageDto(BaseModel):
    id: str
    variantId: str | None
    imageUrl: str
    isThumbnail: bool
    sortOrder: int
    kind: str = "GALLERY"


class BrandSummaryDto(BaseModel):
    id: str
    name: str
    logoUrl: str | None


class RecommendedProductDto(BaseModel):
    """Just the fields `web` needs to render a product card, plus the ranking scores.

    Field names/casing/nesting mirror product-service's `ProductResponseDto`
    (`product-service/src/routes/dto/product-response.dto.ts`) field-for-field —
    `brand` is the same nested `{id, name, logoUrl}` shape there, not a plain string.
    """

    id: str
    sku: str
    name: str
    slug: str
    frameShape: FrameShape
    basePrice: float
    brand: BrandSummaryDto
    images: list[ProductImageDto]
    faceShapes: list[FaceShape]
    # Hybrid ranking parts (all in [0, 1]); defaults keep `product_client.list_products` parsing.
    preferenceScore: float = 0.0
    faceFitScore: float = 0.0
    finalScore: float = 0.0
    # Closeness to the nearest wishlist item (raw, before ranking); 0 when the term is off.
    likeSimilarity: float = 0.0
    reasons: list[str] = Field(default_factory=list)


class CatalogVariantDto(BaseModel):
    color: str | None = None
    colorHex: str | None = None


class CatalogProductDto(BaseModel):
    """One product of the full catalog (`ProductClient.list_catalog`) — the card fields of
    `RecommendedProductDto` plus what the ranker features need (`genderTarget`,
    `materialType`, variant colors). `materialType` is checked against the feature enum by
    the client, item by item."""

    id: str
    sku: str
    name: str
    slug: str
    frameShape: FrameShape
    genderTarget: GenderTarget
    materialType: str | None = None
    basePrice: float
    brand: BrandSummaryDto
    images: list[ProductImageDto]
    faceShapes: list[FaceShape]
    variants: list[CatalogVariantDto] = Field(default_factory=list)


class ForYouResponse(BaseModel):
    """`data` of `GET /recommendations/for-you`. `alpha`/`beta` are the effective weights
    (β=0 without a face analysis, α=0 when no preference model is loaded); `likeWeight` is the
    share taken by closeness to the wishlist (0 = off or empty wishlist), already removed from
    `alpha`/`beta`."""

    items: list[RecommendedProductDto]
    faceShape: FaceShape | None = None
    faceAnalysisId: str | None = None
    modelVersion: str | None = None
    alpha: float
    beta: float
    likeWeight: float = 0.0
