import { authHeaders } from "./auth-headers";

describe("authHeaders", () => {
  it("returns a Bearer Authorization header for the token (AC4)", () => {
    expect(authHeaders("abc")).toEqual({ Authorization: "Bearer abc" });
  });
});
