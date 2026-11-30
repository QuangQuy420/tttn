import { HttpService } from '@nestjs/axios';
import {
  HttpException,
  HttpStatus,
  Injectable,
  Logger,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AxiosError } from 'axios';
import { firstValueFrom } from 'rxjs';
import { AppConfig } from '../config/configuration';
import { ActivateModelDto } from '../routes/dto/activate-model.dto';

const FACE_PROCESSING_SERVICE = 'face-processing-service';
const RECOMMENDATION_SERVICE = 'recommendation-service';

/**
 * Forwards `/api/admin/ai/*` and `/api/admin/analytics/*` requests to the
 * `/admin/*` routes of `face-processing-service` and
 * `recommendation-service`. Those routes are internal (no JWT), so every
 * call carries `X-Internal-Key`; the admin permission check happens here at
 * the gateway. Holds no business logic — responses (and upstream errors,
 * e.g. the 400 for an invalid date range) are passed through as-is. The
 * only write is the model switch (`PUT /admin/models/active`), which also
 * sends `X-User-Id`.
 */
@Injectable()
export class AdminAnalyticsProxyService {
  private readonly logger = new Logger(AdminAnalyticsProxyService.name);
  private readonly faceProcessingServiceUrl: string;
  private readonly recommendationServiceUrl: string;
  private readonly internalApiKey: string;

  constructor(
    private readonly httpService: HttpService,
    private readonly configService: ConfigService,
  ) {
    const app = this.configService.get<AppConfig>('app')!;
    this.faceProcessingServiceUrl = app.faceProcessingServiceUrl;
    this.recommendationServiceUrl = app.recommendationServiceUrl;
    this.internalApiKey = app.internalApiKey;
  }

  getFaceShapeModelInfo(): Promise<unknown> {
    return this.forwardGet(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      '/admin/model-info',
    );
  }

  getPreferenceModelInfo(): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/model-info',
    );
  }

  listFaceShapeModels(): Promise<unknown> {
    return this.forwardGet(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      '/admin/models',
    );
  }

  getFaceShapeModel(version: string): Promise<unknown> {
    return this.forwardGet(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      `/admin/models/${encodeURIComponent(version)}`,
    );
  }

  getFaceShapeModelFile(version: string, name: string): Promise<unknown> {
    return this.forwardGet(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      `/admin/models/${encodeURIComponent(version)}/files/${encodeURIComponent(name)}`,
    );
  }

  activateFaceShapeModel(
    body: ActivateModelDto,
    updatedByUserId: string,
  ): Promise<unknown> {
    return this.forwardPut(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      '/admin/models/active',
      body,
      updatedByUserId,
    );
  }

  listPreferenceModels(): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/models',
    );
  }

  getPreferenceModel(version: string): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      `/admin/models/${encodeURIComponent(version)}`,
    );
  }

  getPreferenceModelFile(version: string, name: string): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      `/admin/models/${encodeURIComponent(version)}/files/${encodeURIComponent(name)}`,
    );
  }

  activatePreferenceModel(
    body: ActivateModelDto,
    updatedByUserId: string,
  ): Promise<unknown> {
    return this.forwardPut(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/models/active',
      body,
      updatedByUserId,
    );
  }

  getDailyEvents(params: Record<string, unknown>): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/analytics/events/daily',
      params,
    );
  }

  getFunnel(params: Record<string, unknown>): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/analytics/funnel',
      params,
    );
  }

  getTopProducts(params: Record<string, unknown>): Promise<unknown> {
    return this.forwardGet(
      this.recommendationServiceUrl,
      RECOMMENDATION_SERVICE,
      '/admin/analytics/top-products',
      params,
    );
  }

  getFaceShapeDistribution(params: Record<string, unknown>): Promise<unknown> {
    return this.forwardGet(
      this.faceProcessingServiceUrl,
      FACE_PROCESSING_SERVICE,
      '/admin/analytics/face-shapes',
      params,
    );
  }

  private async forwardGet(
    baseUrl: string,
    serviceLabel: string,
    path: string,
    params?: Record<string, unknown>,
  ): Promise<unknown> {
    try {
      const response = await firstValueFrom(
        this.httpService.get(`${baseUrl}${path}`, {
          params,
          headers: { 'X-Internal-Key': this.internalApiKey },
        }),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, serviceLabel, path);
    }
  }

  /** Same as `forwardGet`, plus the admin's id as `X-User-Id` (who switched the model). */
  private async forwardPut(
    baseUrl: string,
    serviceLabel: string,
    path: string,
    body: unknown,
    userId: string,
  ): Promise<unknown> {
    try {
      const response = await firstValueFrom(
        this.httpService.put(`${baseUrl}${path}`, body, {
          headers: {
            'X-Internal-Key': this.internalApiKey,
            'X-User-Id': userId,
          },
        }),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, serviceLabel, path);
    }
  }

  /**
   * Maps a downstream failure to a clear gateway-side error instead of
   * letting it surface as an unhandled 500:
   * - downstream responded (e.g. 400, 403) -> passthrough its status/body.
   * - downstream timed out -> 504 Gateway Timeout.
   * - downstream unreachable (connection refused/reset/DNS) -> 503.
   */
  private toGatewayError(
    error: AxiosError,
    serviceLabel: string,
    path: string,
  ): HttpException {
    if (error.response) {
      return new HttpException(
        error.response.data ?? error.message,
        error.response.status,
      );
    }

    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      this.logger.error(`${serviceLabel} timed out on ${path}: ${error.message}`);
      return new HttpException(
        `${serviceLabel} không phản hồi kịp thời`,
        HttpStatus.GATEWAY_TIMEOUT,
      );
    }

    this.logger.error(`${serviceLabel} unreachable on ${path}: ${error.message}`);
    return new HttpException(
      `Không thể kết nối tới ${serviceLabel}`,
      HttpStatus.SERVICE_UNAVAILABLE,
    );
  }
}
