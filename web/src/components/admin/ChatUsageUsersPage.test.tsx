import { render, screen } from "@testing-library/react";
import { ApiError, getChatUsageByUser, listUsers } from "@/lib/api";
import { ChatUsageUsersPage } from "./ChatUsageUsersPage";

jest.mock("@/lib/auth/session", () => ({ getAccessToken: () => "token" }));
jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  getChatUsageByUser: jest.fn(),
  listUsers: jest.fn(),
}));

const counts = { blocked: 1, errors: 0, geminiCalls: 4, inputTokens: 900, outputTokens: 80 };
const usageMock = jest.mocked(getChatUsageByUser);
const usersMock = jest.mocked(listUsers);

beforeEach(() => {
  usageMock.mockResolvedValue({
    date: "2026-12-20",
    users: [
      { ...counts, userId: "aaaaaaaa-1", questions: 7 },
      { ...counts, userId: "bbbbbbbb-2", questions: 2 },
    ],
  });
});

it("shows names in the order of the API and a short id for an unknown account", async () => {
  usersMock.mockResolvedValue({
    data: [{ id: "aaaaaaaa-1", email: "a@example.com", username: "an", roles: [], status: "ACTIVE" }],
    meta: { page: 1, limit: 100, total: 1, totalPages: 1 },
  });
  render(<ChatUsageUsersPage date="2026-12-20" />);

  const first = await screen.findByText("an");
  expect(first.parentElement).toHaveTextContent("an7149008");
  expect(screen.getByText("Mã bbbbbbbb")).toBeInTheDocument();
});

it("still shows the counts when the account list is forbidden", async () => {
  usersMock.mockRejectedValue(new ApiError("Không có quyền", 403));
  render(<ChatUsageUsersPage date="2026-12-20" />);

  expect(await screen.findByText("Mã aaaaaaaa")).toBeInTheDocument();
});
