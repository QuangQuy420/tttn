import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ApiError, eraseChats, getLatestChat, sendChatMessage } from "@/lib/api";
import { removeAccessToken, saveAccessToken } from "@/lib/auth/session";
import type { ChatAnswer, ChatMessage } from "@/types/chat";
import { ChatWidget } from "./ChatWidget";

jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  getLatestChat: jest.fn(),
  sendChatMessage: jest.fn(),
  eraseChats: jest.fn(),
}));

const getLatestMock = jest.mocked(getLatestChat);
const sendMock = jest.mocked(sendChatMessage);

function message(id: string, role: ChatMessage["role"], content: string): ChatMessage {
  return { id, role, status: "OK", content, products: [], createdAt: "2026-12-20T00:00:00Z" };
}

const ANSWER: ChatAnswer = {
  conversationId: "c1",
  userMessage: message("m1", "USER", "Kính tròn?"),
  answer: {
    ...message("m2", "ASSISTANT", "Bạn thử <b>Luna</b> nhé"),
    products: [
      {
        id: "p1",
        name: "Luna Round",
        slug: "luna-round",
        brand: "Persol",
        frameShape: "ROUND",
        price: 450000,
        thumbnailUrl: null,
        stockStatus: "LOW_STOCK",
      },
    ],
  },
};

async function open() {
  render(<ChatWidget />);
  await userEvent.click(screen.getByRole("button", { name: "Hỏi trợ lý AI" }));
}

describe("ChatWidget", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    localStorage.clear();
    getLatestMock.mockResolvedValue({ conversationId: null, messages: [] });
  });

  it("asks a signed-out visitor to log in and calls no API", async () => {
    await open();

    expect(screen.getByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", "/login");
    expect(getLatestMock).not.toHaveBeenCalled();
  });

  it("shows the answer as plain text with a product card", async () => {
    saveAccessToken("token-1");
    sendMock.mockResolvedValue(ANSWER);
    await open();

    await userEvent.type(screen.getByLabelText("Câu hỏi của bạn"), "Kính tròn?{Enter}");

    expect(await screen.findByText("Bạn thử <b>Luna</b> nhé")).toBeInTheDocument();
    const card = screen.getByRole("link", { name: /Luna Round/ });
    expect(card).toHaveAttribute("href", "/products/luna-round");
    expect(card).toHaveTextContent("Sắp hết");
    expect(sendMock).toHaveBeenCalledWith("token-1", "Kính tròn?", null);

    await userEvent.type(screen.getByLabelText("Câu hỏi của bạn"), "Rẻ hơn?{Enter}");
    expect(sendMock).toHaveBeenLastCalledWith("token-1", "Rẻ hơn?", "c1");
  });

  it("shows the error and keeps the question when the assistant fails", async () => {
    saveAccessToken("token-1");
    sendMock.mockRejectedValue(new ApiError("Trợ lý đang hết lượt miễn phí", 503));
    await open();

    await userEvent.type(screen.getByLabelText("Câu hỏi của bạn"), "Kính tròn?{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent("hết lượt miễn phí");
    expect(screen.getByLabelText("Câu hỏi của bạn")).toHaveValue("Kính tròn?");
  });

  it("warns and sends nothing while the question holds personal data", async () => {
    saveAccessToken("token-1");
    await open();
    const input = screen.getByLabelText("Câu hỏi của bạn");

    await userEvent.type(input, "Gọi mình 0901234567{Enter}");

    expect(screen.getByRole("alert")).toHaveTextContent("số điện thoại");
    expect(screen.getByRole("button", { name: "Gửi" })).toBeDisabled();
    expect(sendMock).not.toHaveBeenCalled();

    await userEvent.clear(input);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("erases the conversation after a confirmation", async () => {
    saveAccessToken("token-1");
    getLatestMock.mockResolvedValue({
      conversationId: "c1",
      messages: [message("m1", "USER", "Câu hỏi cũ")],
    });
    jest.spyOn(window, "confirm").mockReturnValue(true);
    jest.mocked(eraseChats).mockResolvedValue();
    await open();
    await screen.findByText("Câu hỏi cũ");

    await userEvent.click(screen.getByRole("button", { name: "Xoá cuộc trò chuyện" }));

    expect(eraseChats).toHaveBeenCalledWith("token-1");
    expect(screen.queryByText("Câu hỏi cũ")).not.toBeInTheDocument();
  });

  it("clears the messages on sign-out", async () => {
    saveAccessToken("token-1");
    getLatestMock.mockResolvedValue({
      conversationId: "c1",
      messages: [message("m1", "USER", "Câu hỏi cũ")],
    });
    await open();
    expect(await screen.findByText("Câu hỏi cũ")).toBeInTheDocument();

    act(() => removeAccessToken());
    getLatestMock.mockResolvedValue({ conversationId: null, messages: [] });
    await act(async () => saveAccessToken("token-2"));

    expect(screen.queryByText("Câu hỏi cũ")).not.toBeInTheDocument();
    expect(getLatestMock).toHaveBeenLastCalledWith("token-2");
  });
});
