export { ApiError, apiFetch, apiFetchData, apiFetchPage, getFieldErrors } from "./client";

export {
  login,
  register,
  forgotPassword,
  resetPassword,
} from "./auth";

export {
  getMyProfile,
  updateMyProfile,
  changePassword,
  getMyAddresses,
  createMyAddress,
  updateMyAddress,
  deleteMyAddress,
} from "./users";

export { createBrand, deleteBrand, getBrands, updateBrand } from "./brands";
export { analyzeFace, deleteFaceAnalysisHistory, getFaceAnalysisHistory } from "./face";
export { getForYouRecommendations, getRecommendations } from "./recommendations";
export { postEvents } from "./events";
export { eraseChats, getChatUsage, getChatUsageByUser, getLatestChat, sendChatMessage } from "./chat";

export {
  createProduct,
  createCategory,
  createVariant,
  deleteProduct,
  deleteCategory,
  deleteProductImage,
  deleteVariant,
  getCategories,
  getProductById,
  getProductBySlug,
  getProducts,
  setProductImageThumbnail,
  updateProduct,
  updateCategory,
  updateVariant,
  uploadProductImage,
} from "./products";
export type { ProductReadOptions } from "./products";

export {
  addCartItem,
  clearCart,
  getCart,
  refreshCart,
  removeCartItem,
  updateCartItem,
} from "./cart";

export {
  addToWishlist,
  getWishlist,
  getWishlistProductIds,
  removeFromWishlist,
} from "./wishlist";

export {
  createReview,
  deleteMyReview,
  getAdminReviews,
  getMyReview,
  getProductReviews,
  getReviewSummary,
  setReviewStatus,
  updateMyReview,
} from "./reviews";

export {
  cancelOrder,
  checkout,
  getOrderById,
  getOrders,
} from "./orders";

export {
  createRole,
  deleteRole,
  listPermissions,
  listRoles,
  updateRole,
} from "./roles";

export { assignRoleToUser, listUsers, removeRoleFromUser } from "./admin-users";
export type { AdminUser } from "./admin-users";

export {
  getAdminOrderDetail,
  getAdminOrdersSummary,
  listAdminOrders,
  updateOrderStatusAdmin,
} from "./admin-orders";

export {
  getOrderSagaLogs,
  getSagaLogDays,
  getSagaLogsForDay,
} from "./admin-saga-logs";

export {
  activateFaceShapeModel,
  activatePreferenceModel,
  getDailyEventCounts,
  getFaceShapeDistribution,
  getFaceShapeModelDetail,
  getFaceShapeModelFile,
  getFaceShapeModelInfo,
  getFaceShapeModels,
  getFunnel,
  getPreferenceModelDetail,
  getPreferenceModelFile,
  getPreferenceModelInfo,
  getPreferenceModels,
  getTopProducts,
} from "./admin-analytics";

export { getSagaSettings, updateSagaSettings } from "./admin-settings";
export type { SagaSettings, UpdateSagaSettingsRequest } from "./admin-settings";
