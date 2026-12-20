// Warranty and returns of the shop's one common policy. Same text as chat-service/app/data/shop_policy.json, which the AI
// assistant answers from; shop-policy.test.ts fails when the two differ.
export const SHOP_POLICY = {
  bao_hanh: [
    "Gọng kính: 12 tháng, tính từ ngày nhận hàng.",
    "Lớp mạ hoặc sơn tự bong: 6 tháng.",
    "Chỉ bảo hành lỗi sản xuất: hở mối hàn, gãy bản lề, lỏng ốc.",
    "Vệ sinh, siết ốc, nắn chỉnh gọng miễn phí.",
  ],
  khong_bao_hanh: [
    "Rơi vỡ, đè cong, trầy xước khi sử dụng.",
    "Hư do hóa chất, nhiệt độ cao.",
    "Đã tự sửa ở nơi khác.",
    "Mất kính.",
  ],
  doi_tra: [
    "Trong 7 ngày, tính từ ngày nhận hàng.",
    "Kính chưa sử dụng, chưa lắp tròng theo độ.",
    "Còn đủ hộp, khăn lau và phụ kiện.",
    "Lỗi của shop hoặc lỗi sản xuất: shop chịu phí gửi trả.",
    "Khách đổi ý: khách chịu phí gửi trả.",
    "Hoàn tiền về thẻ sau khi shop kiểm tra kính.",
  ],
  can_chuan_bi: ["Mã đơn hàng.", "Kính cần bảo hành hoặc đổi trả."],
};
