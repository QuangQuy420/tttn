interface LogoProps {
  // "light" = dark ink for the light storefront background; "dark" = light ink for the admin
  // sidebar's dark background.
  variant?: "light" | "dark";
  className?: string;
}

// Brand mark (glasses icon) + visible "Smart Eyewear" wordmark (AC9). The icon is decorative
// (aria-hidden), so a wrapping link's accessible name is the wordmark text. Same mark as
// src/app/icon.svg (favicon, AC10) — keep the two in sync.
export function Logo({ variant = "light", className }: LogoProps) {
  return (
    <span className={`logo logo--${variant}${className ? ` ${className}` : ""}`}>
      <svg
        className="logo__mark"
        viewBox="0 0 48 48"
        width="36"
        height="36"
        aria-hidden="true"
        focusable="false"
      >
        <rect width="48" height="48" rx="12" fill="var(--color-accent)" />
        <g fill="none" stroke="#fefcf9" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          <circle cx="15" cy="26" r="7" />
          <circle cx="33" cy="26" r="7" />
          <path d="M22 25c1.3-1.6 2.7-1.6 4 0" />
          <path d="M8 24 6 17" />
          <path d="M40 24l2-7" />
        </g>
      </svg>
      <span className="logo__name">Smart Eyewear</span>
    </span>
  );
}
