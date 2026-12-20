import type { Metadata } from "next";
import Link from "next/link";
import { siteInfo } from "@/lib/site-info";

export const metadata: Metadata = {
  title: "Giới thiệu | Smart Eyewear",
};

const TECHNOLOGIES = [
  {
    title: "Phân tích dáng khuôn mặt bằng AI",
    text: "Mô hình học máy nhận diện dáng khuôn mặt của bạn (oval, tròn, vuông, trái tim, kim cương, dài) từ một tấm ảnh, rồi gợi ý dáng gọng phù hợp.",
  },
  {
    title: "Thử kính thực tế tăng cường (AR)",
    text: "Camera theo dõi khuôn mặt trực tiếp trên trình duyệt và đặt gọng kính lên mắt bạn theo thời gian thực — không cần cài ứng dụng.",
  },
  {
    title: "Gợi ý cá nhân hóa",
    text: "Hệ thống kết hợp dáng khuôn mặt với sở thích mua sắm của bạn để xếp hạng những mẫu gọng đáng thử nhất.",
  },
  {
    title: "Trợ lý tư vấn AI",
    text: "Bạn có thể trò chuyện với trợ lý AI ở góc phải màn hình để được tư vấn chọn gọng theo nhu cầu, ngân sách và phong cách.",
  },
];

// AC13: static company introduction — about the shop, the AI/AR technology and the face-photo
// privacy commitment. Company details come from siteInfo (AC19).
export default function AboutPage() {
  return (
    <div className="info-page">
      <section className="info-page__hero">
        <p className="info-page__eyebrow">Về chúng tôi</p>
        <h1 className="info-page__title">{siteInfo.name}</h1>
        <p className="info-page__lead">{siteInfo.slogan}</p>
        <p className="info-page__text">{siteInfo.intro}</p>
      </section>

      <section className="info-page__section" aria-labelledby="about-mission">
        <h2 id="about-mission" className="info-page__heading">Sứ mệnh</h2>
        <p className="info-page__text">
          Chọn kính online thường khó vì bạn không biết gọng nào hợp với khuôn mặt mình. Chúng tôi
          muốn việc mua kính trên mạng dễ như đến cửa hàng: biết dáng mặt của mình, thử trước khi
          mua, và nhận tư vấn tận tình.
        </p>
      </section>

      <section className="info-page__section" aria-labelledby="about-tech">
        <h2 id="about-tech" className="info-page__heading">Công nghệ AI &amp; AR</h2>
        <div className="info-page__cards">
          {TECHNOLOGIES.map((item) => (
            <article key={item.title} className="info-card">
              <h3 className="info-card__title">{item.title}</h3>
              <p className="info-card__text">{item.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="info-page__section info-page__privacy" aria-labelledby="about-privacy">
        <h2 id="about-privacy" className="info-page__heading">Cam kết bảo mật ảnh khuôn mặt</h2>
        <ul className="info-page__list">
          <li>Ảnh khuôn mặt chỉ dùng để phân tích tức thời, không bao giờ được lưu trữ hay chia sẻ.</li>
          <li>Hình ảnh thử kính AR được xử lý ngay trên trình duyệt của bạn, không gửi lên máy chủ.</li>
          <li>Bạn có thể xóa lịch sử kết quả phân tích bất cứ lúc nào ngay trên trang Phân tích khuôn mặt.</li>
        </ul>
      </section>

      <section className="info-page__cta">
        <h2 className="info-page__heading">Bắt đầu tìm gọng kính của bạn</h2>
        <div className="info-page__cta-actions">
          <Link href="/face-analysis" className="btn btn--primary">
            Phân tích khuôn mặt
          </Link>
          <Link href="/" className="btn btn--outline">
            Xem sản phẩm
          </Link>
        </div>
      </section>
    </div>
  );
}
