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

/** Timeout of the chat call (an LLM reply is slower than the shared timeout). */
const CHAT_TIMEOUT_MS = 30000;

/**
 * Forwards `/api/recommendations` and `/api/chat` requests to
 * `recommendation-service`.
 * Holds no business logic of its own — it's a thin, typed HTTP client (per
 * README: gateway owns no data, only proxies).
 *
 * The caller's identity (when known) is forwarded as `X-User-Id`:
 * required for `for-you`, optional for `recommend` (guests stay anonymous).
 */
@Injectable()
export class RecommendationProxyService {
  private readonly logger = new Logger(RecommendationProxyService.name);
  private readonly baseUrl: string;

  constructor(
    private readonly httpService: HttpService,
    private readonly configService: ConfigService,
  ) {
    this.baseUrl = this.configService.get<AppConfig>('app')!.recommendationServiceUrl;
  }

  async recommend(
    body: Record<string, unknown>,
    userId?: string,
  ): Promise<unknown> {
    const path = '/recommend';

    try {
      const response = await firstValueFrom(
        this.httpService.post(
          `${this.baseUrl}${path}`,
          body,
          userId ? { headers: { 'X-User-Id': userId } } : undefined,
        ),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, path);
    }
  }

  /** Forwards the chat body as-is; no user id is sent (the chat is anonymous). */
  async chat(body: Record<string, unknown>): Promise<unknown> {
    const path = '/chat';

    try {
      const response = await firstValueFrom(
        this.httpService.post(`${this.baseUrl}${path}`, body, {
          timeout: CHAT_TIMEOUT_MS,
        }),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, path);
    }
  }

  async forYou(
    userId: string,
    query: Record<string, unknown>,
  ): Promise<unknown> {
    const path = '/recommendations/for-you';

    try {
      const response = await firstValueFrom(
        this.httpService.get(`${this.baseUrl}${path}`, {
          headers: { 'X-User-Id': userId },
          params: query,
        }),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, path);
    }
  }

  /**
   * Maps a downstream failure to a clear gateway-side error instead of
   * letting it surface as an unhandled 500:
   * - downstream responded (e.g. 400) -> passthrough its status/body.
   * - downstream timed out -> 504 Gateway Timeout.
   * - downstream unreachable (connection refused/reset/DNS) -> 503.
   */
  private toGatewayError(error: AxiosError, path: string): HttpException {
    if (error.response) {
      return new HttpException(
        error.response.data ?? error.message,
        error.response.status,
      );
    }

    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      this.logger.error(`recommendation-service timed out on ${path}: ${error.message}`);
      return new HttpException(
        'recommendation-service không phản hồi kịp thời',
        HttpStatus.GATEWAY_TIMEOUT,
      );
    }

    this.logger.error(`recommendation-service unreachable on ${path}: ${error.message}`);
    return new HttpException(
      'Không thể kết nối tới recommendation-service',
      HttpStatus.SERVICE_UNAVAILABLE,
    );
  }
}
