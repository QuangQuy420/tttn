import Link from "next/link";
import { Logo } from "@/components/common/Logo";
import { siteInfo } from "@/lib/site-info";

const SHOP_LINKS = [
  { href: "/", label: "Tất cả sản phẩm" },
  { href: "/face-analysis", label: "Phân tích khuôn mặt" },
  { href: "/try-on", label: "Thử kính AR" },
  { href: "/wishlist", label: "Danh sách yêu thích" },
];

// Policies live as FAQ items on /contact (plan Q5) — these anchors match the FAQ item ids there.
const SUPPORT_LINKS = [
  { href: "/contact#faq-doi-tra", label: "Chính sách đổi trả" },
  { href: "/contact#faq-bao-hanh", label: "Chính sách bảo hành" },
  { href: "/contact#faq-van-chuyen", label: "Vận chuyển & giao hàng" },
  { href: "/contact#faq-bao-mat-anh", label: "Bảo mật ảnh khuôn mặt" },
  { href: "/contact#faq", label: "Câu hỏi thường gặp" },
];

// AC15: multi-column footer (brand, Mua sắm, Hỗ trợ, Liên hệ) + social links.
// AC16 / FR12: the face-photo trust note and the copyright line are kept in the bottom bar.
export function Footer() {
  return (
    <footer className="site-footer">
      <div className="site-footer__grid">
        <div className="site-footer__brand">
          <Link href="/" className="site-footer__logo" aria-label={`${siteInfo.name} — Trang chủ`}>
            <Logo variant="dark" />
          </Link>
          <p className="site-footer__intro">{siteInfo.intro}</p>
          <ul className="site-footer__social" aria-label="Mạng xã hội">
            {siteInfo.socialLinks.map((social) => (
              <li key={social.label}>
                <a
                  href={social.href}
                  className="site-footer__social-link"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {social.label}
                </a>
              </li>
            ))}
          </ul>
        </div>

        <nav className="site-footer__column" aria-label="Mua sắm">
          <h2 className="site-footer__heading">Mua sắm</h2>
          <ul className="site-footer__links">
            {SHOP_LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="site-footer__link">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <nav className="site-footer__column" aria-label="Hỗ trợ">
          <h2 className="site-footer__heading">Hỗ trợ</h2>
          <ul className="site-footer__links">
            {SUPPORT_LINKS.map((link) => (
              <li key={link.href}>
                <Link href={link.href} className="site-footer__link">
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        <div className="site-footer__column">
          <h2 className="site-footer__heading">Liên hệ</h2>
          <ul className="site-footer__links site-footer__contact">
            <li>{siteInfo.address}</li>
            <li>
              Hotline:{" "}
              <a href={siteInfo.hotlineHref} className="site-footer__link">
                {siteInfo.hotline}
              </a>
            </li>
            <li>
              Email:{" "}
              <a href={`mailto:${siteInfo.email}`} className="site-footer__link">
                {siteInfo.email}
              </a>
            </li>
            <li>{siteInfo.workingHours}</li>
          </ul>
        </div>
      </div>

      <div className="site-footer__bottom">
        <div className="site-footer__trust">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M12 2l8 4v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-4z" />
          </svg>
          <p>Ảnh khuôn mặt của bạn không bao giờ được lưu trữ hay chia sẻ — chỉ dùng để phân tích tức thời.</p>
        </div>
        <p className="site-footer__copyright">
          &copy; {new Date().getFullYear()} {siteInfo.name}. Bảo lưu mọi quyền.
        </p>
      </div>
    </footer>
  );
}
