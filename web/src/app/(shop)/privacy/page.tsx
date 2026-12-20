import type { Metadata } from "next";
import Link from "next/link";
import { InfoPage, InfoSection } from "@/components/common/InfoPage";

export const metadata: Metadata = { title: "Chính sách bảo mật | Smart Eyewear" };

export default function Privacy() {
  return (
    <InfoPage
      title="Khuôn mặt của bạn là của bạn"
      intro="Mật khẩu lộ thì đổi được, khuôn mặt thì không. Chúng mình hiểu bạn đang đặt niềm tin vào đâu khi bấm nút tải ảnh lên. Nên dưới đây là những gì Smart Eyewear lưu, không lưu và gửi đi, nói rõ từng mục."
    >
      <InfoSection
        title="Ảnh khuôn mặt"
        lead="Bạn đưa ảnh để được giúp, không phải để được giữ."
        items={[
          "Ảnh bạn tải lên hoặc chụp được gửi tới máy chủ để phân tích tức thời, không được lưu trữ hay chia sẻ.",
          "Hệ thống lưu kết quả vào tài khoản của bạn: dáng mặt, các số đo tỉ lệ và độ tin cậy.",
          "Khi thử kính qua camera, hình ảnh được xử lý trên trình duyệt, không gửi lên máy chủ. Trình duyệt chỉ tải công cụ nhận diện khuôn mặt từ máy chủ của Google.",
        ]}
      />
      <InfoSection
        title="Tài khoản và đơn hàng"
        lead="Để một chiếc kính tới được tay bạn, chúng mình cần biết gửi cho ai và gửi về đâu."
        items={[
          "Tài khoản: email, tên đăng nhập và thông tin bạn tự điền như họ tên, số điện thoại, ngày sinh, địa chỉ.",
          "Mật khẩu được lưu dưới dạng mã hóa một chiều, không ai đọc lại được.",
          "Đơn hàng: sản phẩm, tên người nhận, số điện thoại và địa chỉ giao hàng.",
        ]}
      />
      <InfoSection
        title="Trợ lý AI"
        lead="Cứ trò chuyện về kính thoải mái, còn chuyện riêng thì bạn giữ lại cho mình nhé."
        items={[
          "Nội dung chat được gửi tới dịch vụ AI của bên thứ ba để trả lời bạn.",
          "Tin nhắn có email, số điện thoại, địa chỉ hay dãy số dài sẽ bị chặn khi hệ thống nhận ra. Bạn vẫn đừng nhập thông tin cá nhân.",
          "Nội dung chat và sở thích kính (dáng, màu, hãng, ngân sách) tự xoá sau 14 ngày.",
          "Bấm “Xoá cuộc trò chuyện” để xoá ngay. Shop chỉ giữ số liệu đếm như số câu hỏi.",
          "Trợ lý không đọc được tài khoản hay đơn hàng của bạn.",
        ]}
      />
      <p>
        Bạn sửa thông tin của mình trong trang <Link href="/profile">Thông tin cá nhân</Link>.
      </p>
      <p className="info-page__closing">
        Tin nhau là chuyện lâu dài. Nói rõ ngay từ đầu là cách chúng mình bắt đầu.
      </p>
    </InfoPage>
  );
}
