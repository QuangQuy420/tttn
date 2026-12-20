"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { formatCount } from "@/components/admin/charts/chart-utils";
import { ErrorState } from "@/components/common/ErrorState";
import { LoadingState } from "@/components/common/LoadingState";
import { ApiError, getChatUsageByUser, listUsers } from "@/lib/api";
import type { AdminUser } from "@/lib/api/admin-users";
import { getAccessToken } from "@/lib/auth/session";
import { formatIsoDateVi } from "@/lib/format/date";
import type { ChatUsageByUser } from "@/types/chat";

const USERS_PER_PAGE = 100;
const MAX_USER_PAGES = 10;

interface ChatUsageUsersPageProps {
  date: string;
}

// Trợ lý AI — who asked on one day, most questions first. Only counts, never what was asked.
export function ChatUsageUsersPage({ date }: ChatUsageUsersPageProps) {
  const [usage, setUsage] = useState<ChatUsageByUser | null>(null);
  const [accounts, setAccounts] = useState<Map<string, AdminUser>>(new Map());
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function run() {
      setUsage(null);
      setError(null);
      const token = getAccessToken();
      if (!token) {
        setError("Vui lòng đăng nhập lại.");
        return;
      }
      try {
        const result = await getChatUsageByUser(token, date);
        const found = await findAccounts(
          token,
          result.users.map((user) => user.userId),
        );
        if (cancelled) return;
        setAccounts(found);
        setUsage(result);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof ApiError ? err.message : "Không thể tải thống kê theo người dùng.");
        }
      }
    }

    void run();

    return () => {
      cancelled = true;
    };
  }, [date]);

  return (
    <>
      <header className="admin-header">
        <div className="admin-header__title">Trợ lý AI — ngày {formatIsoDateVi(date)}</div>
        <div className="admin-header__avatar">AD</div>
      </header>

      <section className="admin-content">
        <Link href="/admin/chat-usage" className="product-detail__back-link">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M19 12H5M12 19l-7-7 7-7" />
          </svg>
          Về thống kê trợ lý AI
        </Link>

        {!usage && !error && <LoadingState label="Đang tải thống kê theo người dùng..." />}
        {error && <ErrorState message={error} />}

        {usage && (
          <div className="admin-table">
            <div className="admin-table__row admin-table__row--chat-usage admin-table__row--head">
              <span>Người dùng</span>
              <span>Câu hỏi</span>
              <span>Chặn</span>
              <span>Gọi Gemini</span>
              <span>Token gửi</span>
              <span>Token trả</span>
            </div>
            {usage.users.map((user) => {
              const account = accounts.get(user.userId);
              return (
                <div
                  key={user.userId}
                  className="admin-table__row admin-table__row--chat-usage admin-table__row--body"
                >
                  <span className="admin-table__name" title={account?.email ?? user.userId}>
                    {account?.username ?? `Mã ${user.userId.slice(0, 8)}`}
                  </span>
                  <span>{formatCount(user.questions)}</span>
                  <span>{formatCount(user.blocked)}</span>
                  <span>{formatCount(user.geminiCalls)}</span>
                  <span>{formatCount(user.inputTokens)}</span>
                  <span>{formatCount(user.outputTokens)}</span>
                </div>
              );
            })}
            {usage.users.length === 0 && (
              <div className="admin-table__empty">Không có ai hỏi trong ngày này.</div>
            )}
          </div>
        )}
      </section>
    </>
  );
}

// user-service has no "users by id" endpoint, so read its list page by page until every id is
// found. Staff without `user:manage-roles` may not read it: they see short ids instead.
async function findAccounts(token: string, userIds: string[]): Promise<Map<string, AdminUser>> {
  const missing = new Set(userIds);
  const found = new Map<string, AdminUser>();
  try {
    for (let page = 1; missing.size > 0 && page <= MAX_USER_PAGES; page += 1) {
      const result = await listUsers(token, page, USERS_PER_PAGE);
      for (const account of result.data) {
        if (missing.delete(account.id)) found.set(account.id, account);
      }
      if (page >= result.meta.totalPages) break;
    }
  } catch {
    // Names are optional, the counts are still worth showing.
  }
  return found;
}
