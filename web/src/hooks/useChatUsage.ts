"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, getChatUsage } from "@/lib/api";
import { getAccessToken } from "@/lib/auth/session";
import { rangeOfLastDays } from "@/lib/format/date-range";
import type { ChatUsage } from "@/types/chat";

interface UseChatUsageResult {
  usage: ChatUsage | null;
  isLoading: boolean;
  error: string | null;
  refetch: () => Promise<void>;
}

// Token statistics of the AI assistant for the last `days` days. Same request handling as
// useAdminAnalytics.ts: only the latest request may update state.
export function useChatUsage(days: number): UseChatUsageResult {
  const [usage, setUsage] = useState<ChatUsage | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const latestRequestRef = useRef(0);

  const load = useCallback(async () => {
    latestRequestRef.current += 1;
    const requestId = latestRequestRef.current;
    const isCurrent = () => latestRequestRef.current === requestId;

    const token = getAccessToken();
    if (!token) {
      setUsage(null);
      setIsLoading(false);
      setError("Vui lòng đăng nhập lại.");
      return;
    }

    setIsLoading(true);
    setError(null);
    try {
      const result = await getChatUsage(token, rangeOfLastDays(days));
      if (isCurrent()) setUsage(result);
    } catch (err) {
      if (isCurrent()) {
        setUsage(null);
        setError(err instanceof ApiError ? err.message : "Không thể tải thống kê trợ lý AI.");
      }
    } finally {
      if (isCurrent()) setIsLoading(false);
    }
  }, [days]);

  useEffect(() => {
    async function runEffect() {
      await load();
    }

    void runEffect();

    return () => {
      latestRequestRef.current += 1;
    };
  }, [load]);

  return { usage, isLoading, error, refetch: load };
}
