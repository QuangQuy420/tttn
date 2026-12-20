// AI glasses assistant. Shapes mirror chat-service's DTOs (app/schemas/chat.py), passed through
// by api-gateway's /api/chat/* and /api/admin/chat/usage.

import type { FrameShape } from "./product";

export type ChatStockStatus = "IN_STOCK" | "LOW_STOCK" | "OUT_OF_STOCK";

export interface ChatProduct {
  id: string;
  name: string;
  slug: string;
  brand: string;
  frameShape: FrameShape;
  price: number;
  thumbnailUrl: string | null;
  // The exact number is never sent. null = not read (messages loaded from history).
  stockStatus: ChatStockStatus | null;
}

export interface ChatMessage {
  id: string;
  role: "USER" | "ASSISTANT";
  status: "OK" | "BLOCKED" | "ERROR";
  content: string;
  products: ChatProduct[];
  createdAt: string;
}

export interface ChatAnswer {
  conversationId: string;
  userMessage: ChatMessage;
  answer: ChatMessage;
}

export interface ChatConversation {
  conversationId: string | null;
  messages: ChatMessage[];
}

export interface ChatUsageTotals {
  questions: number;
  blocked: number;
  errors: number;
  geminiCalls: number;
  inputTokens: number;
  outputTokens: number;
}

export interface ChatUsage {
  from: string;
  to: string;
  model: string;
  configured: boolean;
  totals: ChatUsageTotals;
  // What the same tokens would cost on the paid tier; the free tier costs nothing.
  estimatedCostUsd: number;
  priceInputUsdPer1M: number;
  priceOutputUsdPer1M: number;
  days: (ChatUsageTotals & { date: string })[];
}

// One day, most questions first (top 100). Names come from user-service (listUsers).
export interface ChatUsageByUser {
  date: string;
  users: (ChatUsageTotals & { userId: string })[];
}
