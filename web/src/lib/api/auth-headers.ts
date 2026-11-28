// Shared `Authorization: Bearer <token>` header for authenticated API calls. Kept out of
// client.ts on purpose: some tests replace the whole `./client` module with a jest.mock factory,
// which would leave a helper exported from there undefined.
export function authHeaders(token: string): HeadersInit {
  return {
    Authorization: `Bearer ${token}`,
  };
}
