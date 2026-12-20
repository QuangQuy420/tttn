import type { Metadata } from "next";
import Link from "next/link";
import { InfoPage, InfoSection } from "@/components/common/InfoPage";

export const metadata: Metadata = { title: "Điều khoản sử dụng | Smart Eyewear" };

export default function Terms() {
  return (
    <InfoPage
      title="Vài điều nên nói trước với nhau"
      intro="Ít ai đọc hết điều khoản, vì chúng thường được viết để không ai muốn đọc. Trang này thì ngắn thôi, để bạn biết rõ mình đang đồng ý với điều gì."
    >
      <InfoSection
        title="Về trang này"
        lead="Biết mình đang ở đâu thì mọi thứ dễ tin hơn."
        items={[
          "Đây là đồ án thực tập tốt nghiệp, không phải cửa hàng đang kinh doanh.",
          "Tên các hãng kính thuộc về chủ sở hữu của hãng.",
          "Chính sách trên trang là của shop demo, không phải của hãng.",
        ]}
      />
      <InfoSection
        title="Khi bạn viết đánh giá"
        lead="Một lời nhận xét thật có thể giúp người lạ chọn đúng chiếc kính, hoặc tránh được một lần tiếc."
        items={[
          "Viết thật theo trải nghiệm của bạn, khen hay chê đều được.",
          "Nói về chiếc kính: dáng, màu, chất liệu, cảm giác khi đeo.",
          "Chê sản phẩm thì được, xúc phạm người khác thì không.",
          "Không quảng cáo, không chèn link lạ, không viết lặp đi lặp lại.",
          "Không đưa thông tin cá nhân của bạn hay của người khác vào đánh giá.",
          "Bạn sửa hoặc xoá được đánh giá của mình. Quản trị viên có thể ẩn đánh giá không phù hợp.",
        ]}
      />
      <InfoSection
        title="Khi bạn dùng hệ thống"
        lead="Một trang web chạy tốt là nhờ người làm cẩn thận và người dùng nhẹ tay."
        items={[
          "Không tấn công, dò lỗ hổng, chèn mã lệnh hay gửi yêu cầu liên tục làm nghẽn trang.",
          "Không tìm cách xem dữ liệu của người khác hoặc lừa trợ lý AI làm sai quy tắc.",
          "Trợ lý AI nhận tối đa 10 tin nhắn mỗi phút, 50 câu mỗi ngày, mỗi câu tối đa 500 ký tự.",
          "Trợ lý AI có thể sai. Giá và thông tin đúng là ở trang sản phẩm.",
          "Kết quả phân tích khuôn mặt và gợi ý kính chỉ để tham khảo khi chọn gọng.",
        ]}
      />
      <InfoSection
        title="Bảo vệ thông tin"
        lead="Giữ an toàn cho bạn là việc của cả hai phía. Phần của chúng mình là nói rõ hệ thống làm gì."
        items={[
          "Ảnh khuôn mặt chỉ dùng để phân tích tức thời, không lưu trữ hay chia sẻ.",
          "Nội dung chat được gửi tới dịch vụ AI của bên thứ ba để trả lời bạn và tự xoá khỏi hệ thống sau 14 ngày.",
          "Bấm “Xoá cuộc trò chuyện” là xoá thật, không cần chờ tới hạn.",
          "Tin nhắn có số điện thoại, email, địa chỉ hay dãy số dài sẽ bị chặn khi hệ thống nhận ra.",
          "Máy không nhận ra được hết, nên bạn đừng gửi mật khẩu, mã OTP, số giấy tờ hay số thẻ vào chat và đánh giá.",
        ]}
      />
      <p>
        Chi tiết từng loại dữ liệu nằm ở <Link href="/privacy">Chính sách bảo mật</Link>. Chuyện sau
        khi nhận kính nằm ở <Link href="/warranty">Bảo hành và đổi trả</Link>.
      </p>
      <p className="info-page__closing">
        Cảm ơn bạn đã đọc hết. Không nhiều người làm vậy đâu.
      </p>
    </InfoPage>
  );
}
