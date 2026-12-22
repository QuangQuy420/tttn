import type {
  FaceShapeTag,
  FrameShape,
  GenderTarget,
  MaterialType,
  ProductSort,
} from "@/types/product";
import type { CartUnavailableReason } from "@/types/cart";
import type { OrderStatus, PaymentStatus } from "@/types/order";
import type { SagaLogLevel, SagaLogService, SagaLogStage } from "@/types/saga-log";

// Vietnamese labels for the admin area (Admin Products.dc.html / Product Edit.dc.html mockups
// use Vietnamese copy throughout) — also reused by the storefront (ProductFilters/ProductCard/
// ProductDetailPage), since the whole `web` UI is Vietnamese (see CLAUDE.md).
export const FRAME_SHAPE_LABELS_VI: Record<FrameShape, string> = {
  ROUND: "Gọng tròn",
  SQUARE: "Gọng vuông",
  OVAL: "Oval",
  CAT_EYE: "Mắt mèo",
  AVIATOR: "Phi công",
  RECTANGLE: "Chữ nhật",
  WAYFARER: "Wayfarer",
  RIMLESS: "Không viền",
};

export function formatFrameShapeVi(shape: FrameShape): string {
  return FRAME_SHAPE_LABELS_VI[shape];
}

// FaceShape tag picker labels — matches the mockup's faceShapeDefs where present (oval/round/
// square/heart/diamond); OBLONG isn't in the mockup (only 5 of the 6 backend enum values are
// shown there) so "Dài" is a reasonable Vietnamese label picked for consistency (plan Q2).
export const FACE_SHAPE_LABELS_VI: Record<FaceShapeTag, string> = {
  OVAL: "Oval",
  ROUND: "Tròn",
  SQUARE: "Vuông",
  HEART: "Tim",
  DIAMOND: "Kim cương",
  OBLONG: "Dài",
};

export function formatFaceShapeVi(shape: FaceShapeTag): string {
  return FACE_SHAPE_LABELS_VI[shape];
}

// Fixed display order for the face-shape tag picker (matches the mockup's faceShapeDefs order,
// with OBLONG appended last since the mockup doesn't show it).
export const FACE_SHAPE_TAGS: FaceShapeTag[] = [
  "OVAL",
  "ROUND",
  "SQUARE",
  "HEART",
  "DIAMOND",
  "OBLONG",
];

// Fixed display order for the frame-shape select (matches the mockup's shapeOptions order where
// possible; CAT_EYE/AVIATOR/RECTANGLE renamed to their Vietnamese equivalents already appear
// there, WAYFARER/RIMLESS appended since the mockup's list predates those enum values).
export const FRAME_SHAPES: FrameShape[] = [
  "ROUND",
  "SQUARE",
  "RECTANGLE",
  "AVIATOR",
  "CAT_EYE",
  "OVAL",
  "WAYFARER",
  "RIMLESS",
];

// GenderTarget isn't shown in the mockup (like brandId, it's a required backend field the mockup
// doesn't surface — see plan FR8) — added as a minimal required select so the form can submit a
// valid CreateProductDto.
export const GENDER_TARGET_LABELS_VI: Record<GenderTarget, string> = {
  UNISEX: "Unisex",
  MALE: "Nam",
  FEMALE: "Nữ",
};

export const GENDER_TARGETS: GenderTarget[] = ["UNISEX", "MALE", "FEMALE"];

// Material type labels — mirrors product-service's MaterialType enum. Same wording as the seed's
// free-text `material` for each type (plan T16).
export const MATERIAL_TYPE_LABELS_VI: Record<MaterialType, string> = {
  ACETATE: "Nhựa Acetate",
  METAL: "Kim loại",
  TITANIUM: "Titan",
  TR90: "Nhựa dẻo TR90",
  PLASTIC: "Nhựa",
  MIXED: "Kết hợp kim loại & nhựa",
};

export function formatMaterialTypeVi(type: MaterialType): string {
  return MATERIAL_TYPE_LABELS_VI[type];
}

// Fixed display order for the material-type selects (admin form + storefront filter).
export const MATERIAL_TYPES: MaterialType[] = [
  "ACETATE",
  "METAL",
  "TITANIUM",
  "TR90",
  "PLASTIC",
  "MIXED",
];

// Storefront sort options — mirrors product-service's `sort` query param.
export const PRODUCT_SORT_LABELS_VI: Record<ProductSort, string> = {
  newest: "Mới nhất",
  price_asc: "Giá thấp đến cao",
  price_desc: "Giá cao đến thấp",
  rating: "Đánh giá cao",
};

export const PRODUCT_SORTS: ProductSort[] = ["newest", "price_asc", "price_desc", "rating"];

// Order status labels — mirrors order-service's OrderStatus enum (see @/types/order).
export const ORDER_STATUS_LABELS_VI: Record<OrderStatus, string> = {
  PENDING: "Chờ xác nhận",
  AWAITING_PAYMENT: "Đang chờ thanh toán",
  CONFIRMED: "Đã xác nhận",
  PROCESSING: "Đang xử lý",
  SHIPPING: "Đang giao",
  DELIVERED: "Đã giao",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
};

export function formatOrderStatusVi(status: OrderStatus): string {
  return ORDER_STATUS_LABELS_VI[status];
}

// Payment status labels — mirrors order-service's PaymentStatus enum (see @/types/order).
export const PAYMENT_STATUS_LABELS_VI: Record<PaymentStatus, string> = {
  UNPAID: "Chưa thanh toán",
  PENDING: "Đang xử lý thanh toán",
  PAID: "Đã thanh toán",
  FAILED: "Thanh toán thất bại",
  CANCELLED: "Đã hủy thanh toán",
  REFUNDED: "Đã hoàn tiền",
};

export function formatPaymentStatusVi(status: PaymentStatus): string {
  return PAYMENT_STATUS_LABELS_VI[status] ?? status;
}

// Payment methods payment-service supports, in the order the checkout page offers them.
export const PAYMENT_METHOD_LABELS_VI = {
  CARD: "Thanh toán qua thẻ",
  SEPAY: "Chuyển khoản ngân hàng (quét mã QR)",
} as const;

export function formatPaymentMethodVi(method: string): string {
  return (PAYMENT_METHOD_LABELS_VI as Record<string, string>)[method] ?? method;
}

// Fixed display order for the order-status filter select.
export const ORDER_STATUSES: OrderStatus[] = [
  "PENDING",
  "AWAITING_PAYMENT",
  "CONFIRMED",
  "PROCESSING",
  "SHIPPING",
  "DELIVERED",
  "COMPLETED",
  "CANCELLED",
];

// Saga-log stage labels — mirrors OrderSagaLog.SagaLogStage (see @/types/saga-log). Used on the
// "Nhật ký xử lý đơn hàng" admin screens (plan FR14/FR18) since the raw enum values aren't
// Vietnamese.
export const SAGA_LOG_STAGE_LABELS_VI: Record<SagaLogStage, string> = {
  CREATED: "Tạo đơn hàng",
  STOCK_RESERVE_REQUESTED: "Gửi yêu cầu giữ hàng",
  STOCK_RESERVED: "Đã giữ hàng thành công",
  STOCK_RESERVE_REJECTED: "Giữ hàng thất bại",
  PAYMENT_CREATE_REQUESTED: "Gửi yêu cầu thanh toán",
  PAYMENT_COMPLETED: "Thanh toán thành công",
  PAYMENT_FAILED: "Thanh toán thất bại",
  STOCK_RELEASE_REQUESTED: "Gửi yêu cầu nhả hàng",
  PAYMENT_REFUND_REQUESTED: "Gửi yêu cầu hoàn tiền",
  PAYMENT_REFUNDED: "Hoàn tiền thành công",
  STOCK_RESTOCK_REQUESTED: "Gửi yêu cầu trả hàng về kho",
  RECONCILIATION_RESENT: "Tự động gửi lại lệnh",
  RECONCILIATION_EXHAUSTED: "Hết lượt tự động thử lại",
  DEAD_LETTERED: "Bản tin bị loại bỏ (dead-letter)",
  OUTBOX_FAILED: "Gửi sự kiện thất bại (outbox)",
};

export function formatSagaLogStageVi(stage: SagaLogStage): string {
  return SAGA_LOG_STAGE_LABELS_VI[stage];
}

// Saga-log level labels — mirrors OrderSagaLog.SagaLogLevel.
export const SAGA_LOG_LEVEL_LABELS_VI: Record<SagaLogLevel, string> = {
  INFO: "Bình thường",
  WARN: "Cảnh báo",
};

export function formatSagaLogLevelVi(level: SagaLogLevel): string {
  return SAGA_LOG_LEVEL_LABELS_VI[level];
}

// Saga-log service labels — mirrors OrderSagaLog.SagaLogService. Used for the "nơi bắn sự kiện"/
// "nơi nhận sự kiện" columns on the saga-log detail table.
export const SAGA_LOG_SERVICE_LABELS_VI: Record<SagaLogService, string> = {
  ORDER_SERVICE: "Order Service",
  PRODUCT_SERVICE: "Product Service",
  PAYMENT_SERVICE: "Payment Service",
  MESSAGE_BROKER: "Message Broker",
};

export function formatSagaLogServiceVi(service: SagaLogService | null): string {
  return service ? SAGA_LOG_SERVICE_LABELS_VI[service] : "—";
}

// "Trạng thái" column on the saga-log detail table — one saga-log row is a single event outcome
// (an event fired, a reply received, a retry attempt), so INFO/WARN reads better as "Thành
// công"/"Thất bại" here than the "Bình thường"/"Cảnh báo" wording used for the day/order summary
// screens (SAGA_LOG_LEVEL_LABELS_VI above), which describe a whole day/order's worst level.
export const SAGA_LOG_ROW_STATUS_LABELS_VI: Record<SagaLogLevel, string> = {
  INFO: "Thành công",
  WARN: "Thất bại",
};

export function formatSagaLogRowStatusVi(level: SagaLogLevel): string {
  return SAGA_LOG_ROW_STATUS_LABELS_VI[level];
}

// Why a cart item can't be checked out — shown as a badge on the cart page (AC11).
export const CART_UNAVAILABLE_REASON_LABELS_VI: Record<CartUnavailableReason, string> = {
  PRODUCT_UNAVAILABLE: "Sản phẩm đã ngừng bán",
  VARIANT_REMOVED: "Mẫu này không còn bán",
  OUT_OF_STOCK: "Hết hàng",
  INSUFFICIENT_STOCK: "Không đủ hàng",
};

export function formatCartUnavailableReasonVi(
  reason: CartUnavailableReason | null,
  availableStock: number | null,
): string {
  if (reason === "INSUFFICIENT_STOCK" && availableStock !== null) {
    return `Chỉ còn ${availableStock} sản phẩm`;
  }
  return reason ? CART_UNAVAILABLE_REASON_LABELS_VI[reason] : "Không khả dụng";
}

// Vietnamese titles of the report PNGs shown on the admin model-version detail page (plan
// 2026-11-30-admin-ai-model-versions, T24). Keys are the bundle file names without ".png":
// face-shape runs (confusion / calibration per method) and the preference ranker (evaluation
// figures + the hybrid α / β study, prefixed "hybrid_").
export const MODEL_REPORT_IMAGE_TITLES_VI: Record<string, string> = {
  confusion_svm: "Ma trận nhầm lẫn — SVM (RBF)",
  confusion_rf: "Ma trận nhầm lẫn — Random Forest",
  confusion_xgb: "Ma trận nhầm lẫn — XGBoost",
  confusion_rule_v0: "Ma trận nhầm lẫn — Luật ngưỡng cũ (rule v0)",
  confusion_rule_v1_fitted: "Ma trận nhầm lẫn — Luật ngưỡng v1 (ngưỡng học từ dữ liệu)",
  confusion_rule_v1_literature: "Ma trận nhầm lẫn — Luật ngưỡng v1 (ngưỡng theo tài liệu)",
  calibration_svm: "Biểu đồ hiệu chỉnh xác suất — SVM (RBF)",
  calibration_rf: "Biểu đồ hiệu chỉnh xác suất — Random Forest",
  calibration_xgb: "Biểu đồ hiệu chỉnh xác suất — XGBoost",
  metrics_bar: "So sánh chỉ số giữa các mô hình gợi ý",
  reliability: "Biểu đồ độ tin cậy của xác suất dự đoán",
  feature_importance: "Độ quan trọng của các đặc trưng",
  hybrid_ndcg_vs_alpha: "Nghiên cứu α/β — NDCG@10 theo hệ số α",
  hybrid_ndcg_vs_alpha_by_gamma: "Nghiên cứu α/β — NDCG@10 theo hệ số α, chia theo nhóm γ",
  hybrid_facefit_at_k: "Nghiên cứu α/β — Mức hợp dáng mặt trong top-K",
  hybrid_true_vs_noisy: "Nghiên cứu α/β — Dáng mặt đúng so với dáng mặt dự đoán (có nhiễu)",
};

// Unknown files fall back to their raw name.
export function formatModelReportImageVi(name: string): string {
  return MODEL_REPORT_IMAGE_TITLES_VI[name.replace(/\.png$/, "")] ?? name;
}
