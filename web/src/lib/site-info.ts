// Company / contact details shown in the header top bar, footer, /about, /contact and the admin
// footer — declared once here so they are edited in one place (AC19). Placeholder values for the
// demo shop (plan Q3); replace them with the real company details.

export interface SocialLink {
  label: string;
  href: string;
}

export const siteInfo = {
  name: "Smart Eyewear",
  slogan: "Kính mắt hợp dáng mặt — thử trước, mua sau.",
  intro:
    "Smart Eyewear giúp bạn chọn gọng kính hợp dáng khuôn mặt bằng AI và thử kính trực tiếp trên trình duyệt bằng công nghệ AR.",
  address: "123 Nguyễn Văn Cừ, Phường 4, Quận 5, TP. Hồ Chí Minh",
  hotline: "1900 6868",
  // `tel:` form of the hotline (digits only).
  hotlineHref: "tel:19006868",
  email: "hotro@smarteyewear.vn",
  supportEmail: "kythuat@smarteyewear.vn",
  workingHours: "8:00 – 21:00, Thứ 2 – Chủ nhật",
  socialLinks: [
    { label: "Facebook", href: "https://facebook.com" },
    { label: "Instagram", href: "https://instagram.com" },
    { label: "TikTok", href: "https://tiktok.com" },
    { label: "YouTube", href: "https://youtube.com" },
  ] satisfies SocialLink[],
  // Card brands only — card is the one payment method checkout supports (CheckoutPage.tsx).
  paymentMethods: ["Visa", "Mastercard", "JCB"],
} as const;
