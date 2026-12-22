import type { Metadata } from "next";
import { siteInfo } from "@/lib/site-info";

export const metadata: Metadata = {
  title: "Liên hệ & FAQ | Smart Eyewear",
};

// FAQ ids are the footer's "Hỗ trợ" anchors (/contact#faq-doi-tra, ...) — keep them in sync with
// SUPPORT_LINKS in components/layout/Footer.tsx. Policies are FAQ items here, not separate pages
// (plan Q5).
const FAQ_ITEMS = [
  {
    id: "faq-doi-tra",
    question: "Chính sách đổi trả như thế nào?",
    answer:
      "Bạn được đổi hoặc trả gọng kính trong vòng 7 ngày kể từ khi nhận hàng nếu sản phẩm còn nguyên tem, hộp và chưa lắp tròng. Vui lòng liên hệ hotline hoặc email kèm mã đơn hàng để được hỗ trợ.",
  },
  {
    id: "faq-bao-hanh",
    question: "Gọng kính được bảo hành bao lâu?",
    answer:
      "Mọi gọng kính được bảo hành 12 tháng cho lỗi từ nhà sản xuất (gãy bản lề, bong sơn, lỏng ốc). Bảo hành không áp dụng cho hư hỏng do va đập hoặc sử dụng sai cách.",
  },
  {
    id: "faq-van-chuyen",
    question: "Thời gian giao hàng và phí vận chuyển?",
    answer:
      "Đơn hàng được giao trong 1–3 ngày ở nội thành TP. Hồ Chí Minh và Hà Nội, 3–5 ngày ở các tỉnh thành khác. Bạn có thể theo dõi trạng thái đơn trong mục \"Đơn hàng của tôi\".",
  },
  {
    id: "faq-bao-mat-anh",
    question: "Ảnh khuôn mặt của tôi có bị lưu lại không?",
    answer:
      "Không. Ảnh chụp khi phân tích khuôn mặt chỉ được dùng để phân tích tức thời và không bao giờ được lưu trữ hay chia sẻ. Khi thử kính AR, hình ảnh từ camera được xử lý ngay trên trình duyệt của bạn.",
  },
  {
    id: "faq-chat-ai",
    question: "Trợ lý tư vấn AI hoạt động thế nào?",
    answer:
      "Trợ lý AI dùng dịch vụ Gemini của Google để trả lời và chỉ gợi ý những gọng kính đang có trong cửa hàng. Nội dung tin nhắn được gửi tới Google để tạo câu trả lời, vì vậy bạn đừng nhập thông tin cá nhân nhạy cảm. Lịch sử trò chuyện chỉ lưu trong tab trình duyệt và mất khi bạn đóng tab.",
  },
  {
    id: "faq-chon-gong",
    question: "Làm sao biết gọng kính nào hợp với khuôn mặt tôi?",
    answer:
      "Hãy dùng tính năng Phân tích khuôn mặt để biết dáng mặt của bạn và nhận gợi ý gọng phù hợp, sau đó thử kính AR trực tiếp bằng camera trước khi đặt mua.",
  },
  {
    id: "faq-thanh-toan",
    question: "Cửa hàng hỗ trợ những phương thức thanh toán nào?",
    answer: `Hiện tại cửa hàng nhận thanh toán qua thẻ (${siteInfo.paymentMethods.join(", ")}) hoặc chuyển khoản ngân hàng bằng mã QR.`,
  },
];

// AC14: contact details (from siteInfo, AC19) + an FAQ list whose items open/close with native
// <details> (no client JS needed).
export default function ContactPage() {
  return (
    <div className="info-page">
      <section className="info-page__hero">
        <p className="info-page__eyebrow">Liên hệ</p>
        <h1 className="info-page__title">Chúng tôi luôn sẵn sàng hỗ trợ bạn</h1>
        <p className="info-page__text">
          Cần tư vấn chọn gọng hay hỗ trợ đơn hàng? Hãy liên hệ với {siteInfo.name} qua các kênh
          dưới đây.
        </p>
      </section>

      <section className="info-page__section" aria-labelledby="contact-info">
        <h2 id="contact-info" className="info-page__heading">Thông tin liên hệ</h2>
        <div className="contact-info">
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M12 21s-7-6.1-7-11.2a7 7 0 0 1 14 0C19 14.9 12 21 12 21z" />
                <circle cx="12" cy="9.8" r="2.5" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">Địa chỉ</h3>
              <p className="contact-info__value">{siteInfo.address}</p>
              <p className="contact-info__note">Ghé cửa hàng để thử kính trực tiếp</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <path d="M5 4h3.5l1.5 4.5-2 1.5a12 12 0 0 0 6 6l1.5-2 4.5 1.5V19a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">Hotline</h3>
              <p className="contact-info__value">
                <a href={siteInfo.hotlineHref}>{siteInfo.hotline}</a>
              </p>
              <p className="contact-info__note">Tư vấn miễn phí trong giờ làm việc</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <rect x="3" y="5" width="18" height="14" rx="2" />
                <path d="m3.5 7 8.5 6 8.5-6" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">Email</h3>
              <p className="contact-info__value">
                <a href={`mailto:${siteInfo.email}`}>{siteInfo.email}</a>
              </p>
              <p className="contact-info__note">Phản hồi trong vòng 24 giờ</p>
            </div>
          </div>
          <div className="contact-info__item">
            <span className="contact-info__icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
                <circle cx="12" cy="12" r="9" />
                <path d="M12 7v5l3 2" />
              </svg>
            </span>
            <div className="contact-info__body">
              <h3 className="contact-info__label">Giờ làm việc</h3>
              <p className="contact-info__value">{siteInfo.workingHours}</p>
              <p className="contact-info__note">Mở cửa tất cả các ngày trong tuần</p>
            </div>
          </div>
        </div>
      </section>

      <section id="faq" className="info-page__section" aria-labelledby="faq-heading">
        <h2 id="faq-heading" className="info-page__heading">Câu hỏi thường gặp</h2>
        <div className="faq-list">
          {FAQ_ITEMS.map((item) => (
            <details key={item.id} id={item.id} className="faq-item">
              <summary className="faq-item__question">{item.question}</summary>
              <p className="faq-item__answer">{item.answer}</p>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
