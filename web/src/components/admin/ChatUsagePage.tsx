"use client";

import Link from "next/link";
import { useState } from "react";
import { formatCount } from "@/components/admin/charts/chart-utils";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { useChatUsage } from "@/hooks/useChatUsage";
import { formatIsoDateVi } from "@/lib/format/date";

const RANGE_OPTIONS = [7, 30, 90];

// Trợ lý AI — how many questions and Gemini tokens the chat used. Only counts: no message text
// is shown. A day opens ChatUsageUsersPage.
export function ChatUsagePage() {
  const [days, setDays] = useState(30);
  const { usage, isLoading, error, refetch } = useChatUsage(days);

  const totals = usage?.totals;
  const tokens = totals ? totals.inputTokens + totals.outputTokens : 0;
  const askedGemini = totals ? totals.questions - totals.blocked : 0;
  const activeDays = usage ? usage.days.filter((day) => day.questions > 0).reverse() : [];

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">Trợ lý AI</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <div className="admin-toolbar admin-analytics__toolbar">
          <div className="admin-analytics__ranges" role="group" aria-label="Khoảng thời gian">
            {RANGE_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                className={`btn btn--outline btn--small${option === days ? " btn--selected" : ""}`}
                aria-pressed={option === days}
                onClick={() => setDays(option)}
              >
                {option} ngày
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn btn--outline btn--small admin-analytics__refresh"
            onClick={() => void refetch()}
          >
            Làm mới
          </button>
        </div>

        {isLoading && !usage && <LoadingState label="Đang tải thống kê trợ lý AI..." />}
        {!isLoading && error && <ErrorState message={error} />}

        {usage && totals && (
          <div className="admin-analytics__body" aria-busy={isLoading}>
            <p className="admin-analytics__range" aria-live="polite">
              Từ {formatIsoDateVi(usage.from)} đến {formatIsoDateVi(usage.to)} · Model {usage.model}
              {isLoading && <span className="admin-analytics__reloading"> · Đang tải…</span>}
            </p>
            {!usage.configured && (
              <p className="admin-analytics__note" role="alert">
                Chưa có khoá Gemini: điền GEMINI_API_KEY trong chat-service/.env rồi khởi động lại
                chat-service.
              </p>
            )}

            <div className="admin-stats">
              <Stat label="Câu hỏi" value={formatCount(totals.questions)} />
              <Stat label="Chặn, không trả lời" value={formatCount(totals.blocked)} />
              <Stat label="Lỗi" value={formatCount(totals.errors)} />
              <Stat label="Lượt gọi Gemini" value={formatCount(totals.geminiCalls)} />
              <Stat label="Token gửi đi" value={formatCount(totals.inputTokens)} />
              <Stat label="Token trả về" value={formatCount(totals.outputTokens)} />
              <Stat
                label="Token trung bình mỗi câu"
                value={askedGemini > 0 ? formatCount(Math.round(tokens / askedGemini)) : "0"}
              />
              <Stat
                label="Chi phí nếu trả tiền"
                value={`$${usage.estimatedCostUsd.toLocaleString("vi-VN", { maximumFractionDigits: 4 })}`}
              />
            </div>
            <p className="admin-analytics__note">
              Shop dùng gói miễn phí nên không mất tiền. Chi phí trên là ước tính theo giá gói trả
              phí: ${usage.priceInputUsdPer1M} cho 1 triệu token gửi đi và $
              {usage.priceOutputUsdPer1M} cho 1 triệu token trả về.
            </p>

            <div className="admin-analytics__section">
              <h2 className="admin-analytics__title">Theo ngày</h2>
              <p className="admin-analytics__note">Bấm vào một ngày để xem người dùng nào hỏi nhiều.</p>
              <div className="admin-table">
                <div className="admin-table__row admin-table__row--chat-usage admin-table__row--head">
                  <span>Ngày</span>
                  <span>Câu hỏi</span>
                  <span>Chặn</span>
                  <span>Gọi Gemini</span>
                  <span>Token gửi</span>
                  <span>Token trả</span>
                </div>
                {activeDays.map((day) => (
                  <Link
                    key={day.date}
                    href={`/admin/chat-usage/${day.date}`}
                    className="admin-table__row admin-table__row--chat-usage admin-table__row--body"
                  >
                    <span className="admin-table__name">{formatIsoDateVi(day.date)}</span>
                    <span>{formatCount(day.questions)}</span>
                    <span>{formatCount(day.blocked)}</span>
                    <span>{formatCount(day.geminiCalls)}</span>
                    <span>{formatCount(day.inputTokens)}</span>
                    <span>{formatCount(day.outputTokens)}</span>
                  </Link>
                ))}
                {activeDays.length === 0 && (
                  <div className="admin-table__empty">
                    Chưa có câu hỏi nào trong khoảng thời gian này.
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </section>
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="admin-stat-card">
      <div className="admin-stat-card__label">{label}</div>
      <div className="admin-stat-card__value">{value}</div>
    </div>
  );
}
