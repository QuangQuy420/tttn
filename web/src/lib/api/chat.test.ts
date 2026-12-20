import type { ChatReply } from "@/types/chat";
import { sendChat } from "./chat";

const originalBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL;
const originalFetch = global.fetch;

describe("chat api client", () => {
  beforeEach(() => {
    process.env.NEXT_PUBLIC_API_BASE_URL = "http://localhost:8080/api";
  });

  afterEach(() => {
    process.env.NEXT_PUBLIC_API_BASE_URL = originalBaseUrl;
    global.fetch = originalFetch;
    jest.restoreAllMocks();
  });

  it("sendChat POSTs the message history to /chat and returns the reply data (AC2)", async () => {
    const payload: ChatReply = { reply: "Bạn nên chọn gọng tròn.", products: [] };
    const mockFetch = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ success: true, message: "OK", data: payload }),
    });
    global.fetch = mockFetch as unknown as typeof fetch;
    const messages = [{ role: "user" as const, content: "Mặt tròn nên đeo kính gì?" }];

    const result = await sendChat(messages);

    expect(mockFetch).toHaveBeenCalledWith(
      "http://localhost:8080/api/chat",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ messages }) }),
    );
    expect(result).toEqual(payload);
  });
});
