"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { getAccessToken } from "@/lib/auth/session";
import { openChat } from "@/lib/chat-events";

// Only pages that exist in the app. A link without `href` opens the AI assistant.
const COLUMNS: { title: string; links: { label: string; href?: string }[] }[] = [
  {
    title: "Sản phẩm",
    links: [
      { href: "/how-it-works", label: "Cách hoạt động" },
      { href: "/", label: "Bảng giá" },
      { href: "/faq", label: "Câu hỏi thường gặp" },
      { label: "Trợ lý AI" },
    ],
  },
  {
    title: "Công ty",
    links: [
      { href: "/about", label: "Về chúng tôi" },
      { href: "/contact", label: "Liên hệ" },
    ],
  },
  {
    title: "Pháp lý",
    links: [
      { href: "/privacy", label: "Chính sách bảo mật" },
      { href: "/terms", label: "Điều khoản sử dụng" },
      { href: "/warranty", label: "Bảo hành và đổi trả" },
    ],
  },
];

function subscribeToAuth(onChange: () => void) {
  window.addEventListener("auth-change", onChange);
  return () => window.removeEventListener("auth-change", onChange);
}

// FR12: the face-photo trust note (with its shield icon) is shown on every page, above the
// copyright line. The picture at the bottom is made of the shop's own product photos.
export function Footer() {
  const signedIn = useSyncExternalStore(
    subscribeToAuth,
    () => Boolean(getAccessToken()),
    () => false,
  );

  return (
    <footer className="site-footer">
      <div className="site-footer__inner">
        <div className="site-footer__brand">
          <Link href="/" className="site-logo">
            SMART EYEWEAR
          </Link>
          <p className="site-footer__tagline">
            Xem kính mắt, tìm dáng khuôn mặt của bạn, và thử kính trực tiếp trên trình duyệt.
          </p>
          <div className="site-footer__trust">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M12 2l8 4v6c0 5-3.4 8.5-8 10-4.6-1.5-8-5-8-10V6l8-4z" />
            </svg>
            <p>Ảnh khuôn mặt của bạn không bao giờ được lưu trữ hay chia sẻ — chỉ dùng để phân tích tức thời.</p>
          </div>
        </div>

        <nav className="site-footer__columns" aria-label="Điều hướng cuối trang">
          {COLUMNS.map((column) => (
            <div key={column.title}>
              <h2 className="site-footer__heading">{column.title}</h2>
              <ul className="site-footer__links">
                {column.links.map((link) => (
                  <li key={link.label}>
                    {link.href ? (
                      <Link href={link.href}>{link.label}</Link>
                    ) : (
                      <button type="button" onClick={openChat}>
                        {link.label}
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </nav>

        <div className="site-footer__bottom">
          <p>&copy; {new Date().getFullYear()} Smart Eyewear</p>
          {signedIn ? (
            <div className="site-footer__auth">
              <Link href="/orders">Đơn hàng của tôi</Link>
            </div>
          ) : (
            <div className="site-footer__auth">
              <Link href="/login">Đăng nhập</Link>
              <Link href="/register" className="site-footer__register">
                Đăng ký
              </Link>
            </div>
          )}
        </div>
      </div>

      <div className="site-footer__scene" aria-hidden="true" />
    </footer>
  );
}
