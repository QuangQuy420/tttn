import { act, renderHook } from "@testing-library/react";
import { ApiError, sendChat } from "@/lib/api";
import type { ChatProduct } from "@/types/chat";
import { useChat } from "./useChat";

jest.mock("@/lib/api", () => ({
  sendChat: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));

const mockedSendChat = sendChat as jest.Mock;

// Renders the hook and flushes the microtask that loads the (empty) stored history.
async function renderChat() {
  const rendered = renderHook(() => useChat());
  await act(async () => {});
  return rendered;
}

describe("useChat", () => {
  beforeEach(() => {
    sessionStorage.clear();
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("appends the user message and the assistant reply with products on success (AC2, AC3)", async () => {
    const products = [{ id: "p1", name: "Aviator Classic" }] as ChatProduct[];
    mockedSendChat.mockResolvedValue({ reply: "Bạn nên chọn gọng tròn.", products });
    const { result } = await renderChat();

    await act(async () => {
      await result.current.send("  Mặt tròn nên đeo kính gì?  ");
    });

    expect(mockedSendChat).toHaveBeenCalledWith([
      { role: "user", content: "Mặt tròn nên đeo kính gì?" },
    ]);
    expect(result.current.messages).toEqual([
      { role: "user", content: "Mặt tròn nên đeo kính gì?" },
      { role: "assistant", content: "Bạn nên chọn gọng tròn.", products },
    ]);
    expect(result.current.isSending).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("sets the Vietnamese error message and clears isSending when the AI is unavailable (AC7)", async () => {
    mockedSendChat.mockRejectedValue(new ApiError("Service Unavailable", 503));
    const { result } = await renderChat();

    await act(async () => {
      await result.current.send("Xin chào");
    });

    expect(result.current.error).toBe(
      "Trợ lý tư vấn đang tạm thời không khả dụng. Vui lòng thử lại sau.",
    );
    expect(result.current.isSending).toBe(false);
    expect(result.current.messages).toEqual([{ role: "user", content: "Xin chào" }]);
  });
});
