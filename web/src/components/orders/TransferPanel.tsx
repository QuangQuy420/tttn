"use client";

import { useEffect, useState } from "react";
import { getTransferInfo } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { formatPriceVnd } from "@/lib/format/price";
import type { TransferInfo } from "@/types/order";

const REFRESH_INTERVAL_MS = 5000;

interface TransferPanelProps {
  orderId: string;
  deadline: string | null;
}

// Shown while a bank-transfer order waits for the money: the QR, the account to pay to, and how
// long the order is kept. OrderDetailPage polls the order and removes this panel once it is paid.
export function TransferPanel({ orderId, deadline }: TransferPanelProps) {
  const [info, setInfo] = useState<TransferInfo | null>(null);
  const [qrFailed, setQrFailed] = useState(false);
  const [copied, setCopied] = useState(false);
  const [now, setNow] = useState(() => Date.now());

  // Re-read regularly: the payment is created a moment after the order, and a transfer that is too
  // small lowers the remaining amount (and so the QR).
  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;

    async function load() {
      const token = getAccessToken();
      if (!token) return;
      try {
        const result = await getTransferInfo(token, orderId);
        if (!cancelled) setInfo(result);
      } catch {
        // Not ready yet or a short outage; the next read tries again.
      }
      if (!cancelled) timer = window.setTimeout(load, REFRESH_INTERVAL_MS);
    }

    void load();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [orderId]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const secondsLeft =
    deadline === null ? null : Math.max(0, Math.ceil((Date.parse(deadline) - now) / 1000));

  if (secondsLeft === 0) {
    return (
      <section className="order-detail__section" aria-label="Chuyển khoản">
        <h2>Đã hết thời gian chuyển khoản</h2>
        <p>
          Vui lòng không chuyển khoản nữa, đơn sẽ tự hủy sau ít phút. Nếu bạn vừa chuyển tiền, hãy
          chờ ngân hàng báo về.
        </p>
      </section>
    );
  }

  if (!info) {
    return (
      <section className="order-detail__section" aria-label="Chuyển khoản">
        <p role="status">Đang tạo mã chuyển khoản...</p>
      </section>
    );
  }

  async function copyContent(content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <section className="order-detail__section" aria-labelledby="transfer-heading">
      <h2 id="transfer-heading">Quét mã để chuyển khoản</h2>
      <div className="transfer-panel">
        {qrFailed ? (
          <p className="transfer-panel__qr-missing">
            Không tải được mã QR. Bạn hãy chuyển khoản theo thông tin bên cạnh.
          </p>
        ) : (
          // eslint-disable-next-line @next/next/no-img-element -- external QR image, never cached
          <img
            className="transfer-panel__qr"
            src={info.qrUrl}
            alt={`Mã QR chuyển ${formatPriceVnd(info.remainingAmount)}, nội dung ${info.transferContent}`}
            onError={() => setQrFailed(true)}
          />
        )}
        <div>
          <p>Ngân hàng: {info.bank}</p>
          <p>Số tài khoản: {info.accountNumber}</p>
          {info.accountHolder && <p>Chủ tài khoản: {info.accountHolder}</p>}
          <p>
            Số tiền: <strong>{formatPriceVnd(info.remainingAmount)}</strong>
          </p>
          <p>
            Nội dung: <strong>{info.transferContent}</strong>{" "}
            <button
              type="button"
              className="btn btn--outline btn--small"
              onClick={() => void copyContent(info.transferContent)}
            >
              {copied ? "Đã sao chép" : "Sao chép"}
            </button>
          </p>
          <p>Giữ nguyên nội dung chuyển khoản để đơn được xác nhận tự động.</p>
          {info.receivedAmount > 0 && (
            <p role="status">
              Đã nhận {formatPriceVnd(info.receivedAmount)} trên tổng {formatPriceVnd(info.amount)}.
              Vui lòng chuyển thêm phần còn thiếu.
            </p>
          )}
          {secondsLeft !== null && (
            <p>
              Thời gian còn lại:{" "}
              <strong>
                {Math.floor(secondsLeft / 60)}:{String(secondsLeft % 60).padStart(2, "0")}
              </strong>
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
