import type { Brand, FrameShape, ProductImage } from "./product";

// Mirrors recommendation-service's chat schemas (app/schemas/chat.py), proxied unchanged by
// api-gateway's POST /api/chat.

export type ChatRole = "user" | "assistant";

// One turn of the conversation. The server stores nothing — the web sends the recent history
// (at most 20 messages, each 1..1000 chars, last one from the user) on every call.
export interface ChatMessage {
  role: ChatRole;
  content: string;
}

// Same field shapes as RecommendedProduct (types/recommendation.ts), without scores/reasons.
export interface ChatProduct {
  id: string;
  sku: string;
  name: string;
  slug: string;
  frameShape: FrameShape;
  basePrice: number;
  brand: Brand;
  images: ProductImage[];
}

// `data` of POST /api/chat: the assistant's Vietnamese reply + at most 4 catalog products.
export interface ChatReply {
  reply: string;
  products: ChatProduct[];
}
