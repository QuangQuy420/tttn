import type { ChatMessage, ChatReply } from "@/types/chat";
import { apiFetchData } from "./client";

// Forwards to api-gateway's public POST /api/chat (OptionalJwtGuard, `chat` rate-limit tier),
// which proxies to recommendation-service's POST /chat. Stateless: the caller sends the recent
// history every time; nothing is stored server-side.
export function sendChat(messages: ChatMessage[]): Promise<ChatReply> {
  return apiFetchData<ChatReply>("/chat", {
    method: "POST",
    body: JSON.stringify({ messages }),
  });
}
