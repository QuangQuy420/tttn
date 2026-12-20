import { HttpService } from '@nestjs/axios';
import { ConfigService } from '@nestjs/config';
import { of, throwError } from 'rxjs';
import { ChatProxyService } from './chat-proxy.service';

describe('ChatProxyService', () => {
  const http = { request: jest.fn() };
  const config = {
    get: () => ({ chatServiceUrl: 'http://chat:8000', internalApiKey: 'internal' }),
  };
  const service = new ChatProxyService(
    http as unknown as HttpService,
    config as unknown as ConfigService,
  );

  it('sends the question with the internal key, the user id and a longer timeout', async () => {
    http.request.mockReturnValue(of({ data: { success: true } }));

    await expect(service.sendMessage({ message: 'Chào' }, 'user-1')).resolves.toEqual({
      success: true,
    });

    expect(http.request).toHaveBeenCalledWith({
      method: 'POST',
      url: 'http://chat:8000/chat/messages',
      data: { message: 'Chào' },
      headers: { 'X-User-Id': 'user-1', 'X-Internal-Key': 'internal' },
      timeout: 30_000,
    });
  });

  it('sends no user id for the usage statistics', async () => {
    http.request.mockReturnValue(of({ data: {} }));

    await service.getUsage({ from: '2026-12-01' });

    expect(http.request).toHaveBeenLastCalledWith({
      method: 'GET',
      url: 'http://chat:8000/admin/usage',
      params: { from: '2026-12-01' },
      headers: { 'X-Internal-Key': 'internal' },
    });
  });

  it.each([
    [{ response: { status: 429, data: { message: 'x' } } }, 429],
    [{ code: 'ECONNABORTED', message: 'timeout' }, 504],
    [{ code: 'ECONNREFUSED', message: 'refused' }, 503],
  ])('maps the downstream failure %j to %d', async (error, status) => {
    http.request.mockReturnValue(throwError(() => error));

    await expect(service.getLatestConversation('user-1')).rejects.toMatchObject({ status });
  });
});
