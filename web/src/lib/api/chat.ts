// AI glasses assistant — api-gateway's chat.controller.ts. The gateway reads the user from the
// token, so no user id is sent.

import type { ChatAnswer, ChatConversation, ChatUsage, ChatUsageByUser } from "@/types/chat";
import { authHeaders } from "./auth-headers";
import { apiFetchData } from "./client";

export function sendChatMessage(
  token: string,
  message: string,
  conversationId: string | null,
): Promise<ChatAnswer> {
  return apiFetchData<ChatAnswer>("/chat/messages", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify(conversationId ? { message, conversationId } : { message }),
  });
}

export function getLatestChat(token: string): Promise<ChatConversation> {
  return apiFetchData<ChatConversation>("/chat/conversations/latest", {
    headers: authHeaders(token),
  });
}

// Erases the text of all the caller's chats and the remembered glasses preferences.
export async function eraseChats(token: string): Promise<void> {
  await apiFetchData<null>("/chat/conversations", {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

// `from` / `to` are inclusive YYYY-MM-DD days (max 90).
export function getChatUsage(
  token: string,
  range: { from: string; to: string },
): Promise<ChatUsage> {
  const query = new URLSearchParams(range);
  return apiFetchData<ChatUsage>(`/admin/chat/usage?${query}`, { headers: authHeaders(token) });
}

export function getChatUsageByUser(token: string, date: string): Promise<ChatUsageByUser> {
  return apiFetchData<ChatUsageByUser>(
    `/admin/chat/usage/users?date=${encodeURIComponent(date)}`,
    { headers: authHeaders(token) },
  );
}
