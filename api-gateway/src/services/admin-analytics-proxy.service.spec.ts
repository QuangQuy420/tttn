import { HttpService } from '@nestjs/axios';
import { HttpStatus } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AxiosError, AxiosResponse } from 'axios';
import { of, throwError } from 'rxjs';
import { AdminAnalyticsProxyService } from './admin-analytics-proxy.service';

describe('AdminAnalyticsProxyService', () => {
  let service: AdminAnalyticsProxyService;
  let httpService: { get: jest.Mock; put: jest.Mock };
  let configService: { get: jest.Mock };

  const FACE_PROCESSING_SERVICE_URL = 'http://face-processing-service:8000';
  const RECOMMENDATION_SERVICE_URL = 'http://recommendation-service:8001';
  const INTERNAL_API_KEY = 'test-internal-key';
  const HEADERS = { 'X-Internal-Key': INTERNAL_API_KEY };

  beforeEach(() => {
    httpService = { get: jest.fn(), put: jest.fn() };
    configService = {
      get: jest.fn().mockReturnValue({
        faceProcessingServiceUrl: FACE_PROCESSING_SERVICE_URL,
        recommendationServiceUrl: RECOMMENDATION_SERVICE_URL,
        internalApiKey: INTERNAL_API_KEY,
      }),
    };

    service = new AdminAnalyticsProxyService(
      httpService as unknown as HttpService,
      configService as unknown as ConfigService,
    );
  });

  function axiosResponse<T>(data: T): AxiosResponse<T> {
    return {
      data,
      status: 200,
      statusText: 'OK',
      headers: {},
      config: {} as never,
    };
  }

  const envelope = { success: true, message: 'Thành công', data: { ok: true } };

  it('sends X-Internal-Key to face-processing GET /admin/model-info and returns the body unchanged (AC9)', async () => {
    httpService.get.mockReturnValue(of(axiosResponse(envelope)));

    const result = await service.getFaceShapeModelInfo();

    expect(httpService.get).toHaveBeenCalledWith(
      `${FACE_PROCESSING_SERVICE_URL}/admin/model-info`,
      { params: undefined, headers: HEADERS },
    );
    expect(result).toEqual(envelope);
  });

  it('sends X-Internal-Key to recommendation GET /admin/model-info (AC9)', async () => {
    httpService.get.mockReturnValue(of(axiosResponse(envelope)));

    await service.getPreferenceModelInfo();

    expect(httpService.get).toHaveBeenCalledWith(
      `${RECOMMENDATION_SERVICE_URL}/admin/model-info`,
      { params: undefined, headers: HEADERS },
    );
  });

  it.each([
    ['getDailyEvents', RECOMMENDATION_SERVICE_URL, '/admin/analytics/events/daily'],
    ['getFunnel', RECOMMENDATION_SERVICE_URL, '/admin/analytics/funnel'],
    ['getTopProducts', RECOMMENDATION_SERVICE_URL, '/admin/analytics/top-products'],
    ['getFaceShapeDistribution', FACE_PROCESSING_SERVICE_URL, '/admin/analytics/face-shapes'],
  ] as const)(
    '%s forwards the query params + X-Internal-Key to %s%s (AC9)',
    async (method, baseUrl, path) => {
      httpService.get.mockReturnValue(of(axiosResponse(envelope)));
      const params = { from: '2026-09-01', to: '2026-09-30', source: 'all' };

      const result = await service[method](params);

      expect(httpService.get).toHaveBeenCalledWith(`${baseUrl}${path}`, {
        params,
        headers: HEADERS,
      });
      expect(result).toEqual(envelope);
    },
  );

  it('passes through an upstream 400 (bad date range) with the same status and body (AC11)', async () => {
    const errorEnvelope = {
      success: false,
      message: 'Khoảng thời gian tối đa là 90 ngày',
      error: { code: 'BAD_REQUEST', details: null },
    };
    const axiosError = {
      isAxiosError: true,
      message: 'Request failed with status code 400',
      response: { status: 400, data: errorEnvelope },
    } as AxiosError;
    httpService.get.mockReturnValue(throwError(() => axiosError));

    await expect(
      service.getDailyEvents({ from: '2026-01-01', to: '2026-09-30' }),
    ).rejects.toMatchObject({
      status: HttpStatus.BAD_REQUEST,
      response: errorEnvelope,
    });
  });

  it.each([
    ['listFaceShapeModels', FACE_PROCESSING_SERVICE_URL],
    ['listPreferenceModels', RECOMMENDATION_SERVICE_URL],
  ] as const)(
    '%s sends X-Internal-Key to %s GET /admin/models and returns the body unchanged (AC21)',
    async (method, baseUrl) => {
      httpService.get.mockReturnValue(of(axiosResponse(envelope)));

      const result = await service[method]();

      expect(httpService.get).toHaveBeenCalledWith(`${baseUrl}/admin/models`, {
        params: undefined,
        headers: HEADERS,
      });
      expect(result).toEqual(envelope);
    },
  );

  it.each([
    ['activateFaceShapeModel', FACE_PROCESSING_SERVICE_URL],
    ['activatePreferenceModel', RECOMMENDATION_SERVICE_URL],
  ] as const)(
    '%s PUTs the body to %s/admin/models/active with X-Internal-Key + X-User-Id (AC12, AC21)',
    async (method, baseUrl) => {
      httpService.put.mockReturnValue(of(axiosResponse(envelope)));
      const body = { version: 'v2-full-real-20261005-svm' };

      const result = await service[method](body, 'admin-user-1');

      expect(httpService.put).toHaveBeenCalledWith(`${baseUrl}/admin/models/active`, body, {
        headers: { ...HEADERS, 'X-User-Id': 'admin-user-1' },
      });
      expect(result).toEqual(envelope);
    },
  );

  it('passes through an upstream 400 on activate with the same status and body (AC12)', async () => {
    const errorEnvelope = {
      success: false,
      message: 'Phiên bản mô hình không hợp lệ',
      error: { code: 'BAD_REQUEST', details: null },
    };
    const axiosError = {
      isAxiosError: true,
      message: 'Request failed with status code 400',
      response: { status: 400, data: errorEnvelope },
    } as AxiosError;
    httpService.put.mockReturnValue(throwError(() => axiosError));

    await expect(
      service.activatePreferenceModel({ version: 'v9-missing' }, 'admin-user-1'),
    ).rejects.toMatchObject({
      status: HttpStatus.BAD_REQUEST,
      response: errorEnvelope,
    });
  });

  it('maps an upstream timeout to 504 with a Vietnamese message', async () => {
    const axiosError = {
      isAxiosError: true,
      code: 'ECONNABORTED',
      message: 'timeout of 5000ms exceeded',
    } as AxiosError;
    httpService.get.mockReturnValue(throwError(() => axiosError));

    await expect(service.getFaceShapeModelInfo()).rejects.toMatchObject({
      status: HttpStatus.GATEWAY_TIMEOUT,
      response: 'face-processing-service không phản hồi kịp thời',
    });
  });
});
