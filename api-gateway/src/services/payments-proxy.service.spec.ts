import { HttpService } from '@nestjs/axios';
import { ConfigService } from '@nestjs/config';
import { of, throwError } from 'rxjs';
import { PaymentsProxyService } from './payments-proxy.service';

describe('PaymentsProxyService', () => {
  const URL = 'http://payment-service:3004';
  let httpService: { post: jest.Mock; get: jest.Mock };
  let service: PaymentsProxyService;

  beforeEach(() => {
    httpService = { post: jest.fn(), get: jest.fn() };
    service = new PaymentsProxyService(
      httpService as unknown as HttpService,
      {
        get: () => ({ paymentServiceUrl: URL }),
      } as unknown as ConfigService,
    );
  });

  it('forwards the webhook bytes and signature headers unchanged', async () => {
    httpService.post.mockReturnValue(of({ data: { success: true } }));
    const raw = Buffer.from('{ "id":1 }');

    const result = await service.forwardSepayWebhook(raw, 'sha256=ab', '123');

    expect(result).toEqual({ success: true });
    const [url, body, options] = httpService.post.mock.calls[0];
    expect(url).toBe(`${URL}/payments/sepay/webhook`);
    expect(body).toBe(raw);
    expect(options.headers).toMatchObject({
      'X-SePay-Signature': 'sha256=ab',
      'X-SePay-Timestamp': '123',
    });
  });

  it('keeps the status payment-service answered with', async () => {
    httpService.post.mockReturnValue(
      throwError(() => ({ response: { status: 401, data: { success: false } } })),
    );

    await expect(
      service.forwardSepayWebhook(Buffer.from('{}')),
    ).rejects.toMatchObject({ status: 401 });
  });

  it('answers 503 when payment-service is unreachable, so SePay retries', async () => {
    httpService.post.mockReturnValue(
      throwError(() => ({ code: 'ECONNREFUSED', message: 'refused' })),
    );

    await expect(
      service.forwardSepayWebhook(Buffer.from('{}')),
    ).rejects.toMatchObject({ status: 503 });
  });
});
