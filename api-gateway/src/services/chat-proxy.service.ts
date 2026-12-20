import { HttpService } from '@nestjs/axios';
import { HttpException, HttpStatus, Injectable, Logger } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AxiosError, AxiosRequestConfig } from 'axios';
import { firstValueFrom } from 'rxjs';
import { AppConfig } from '../config/configuration';
import { SendChatMessageDto } from '../routes/dto/send-chat-message.dto';

/**
 * An answer takes one or more Gemini calls; chat-service gives up by itself after 25 s
 * (`CHAT_ANSWER_TIMEOUT_SECONDS`), so this must stay above that.
 */
const ANSWER_TIMEOUT_MS = 30_000;

/**
 * Forwards `/api/chat/*` and `/api/admin/chat/usage*` to `chat-service`.
 * Every chat-service route is internal, so each call carries
 * `X-Internal-Key`; the customer is sent as `X-User-Id`, taken from the
 * verified JWT by the controller. The Gemini key lives only in chat-service.
 */
@Injectable()
export class ChatProxyService {
  private readonly logger = new Logger(ChatProxyService.name);
  private readonly baseUrl: string;
  private readonly internalApiKey: string;

  constructor(
    private readonly httpService: HttpService,
    private readonly configService: ConfigService,
  ) {
    const app = this.configService.get<AppConfig>('app')!;
    this.baseUrl = app.chatServiceUrl;
    this.internalApiKey = app.internalApiKey;
  }

  sendMessage(body: SendChatMessageDto, userId: string): Promise<unknown> {
    return this.forward('/chat/messages', {
      method: 'POST',
      data: body,
      headers: { 'X-User-Id': userId },
      timeout: ANSWER_TIMEOUT_MS,
    });
  }

  getLatestConversation(userId: string): Promise<unknown> {
    return this.forward('/chat/conversations/latest', {
      method: 'GET',
      headers: { 'X-User-Id': userId },
    });
  }

  eraseConversations(userId: string): Promise<unknown> {
    return this.forward('/chat/conversations', {
      method: 'DELETE',
      headers: { 'X-User-Id': userId },
    });
  }

  getUsage(query: Record<string, unknown>): Promise<unknown> {
    return this.forward('/admin/usage', { method: 'GET', params: query });
  }

  getUsageByUser(date: string): Promise<unknown> {
    return this.forward('/admin/usage/users', { method: 'GET', params: { date } });
  }

  private async forward(path: string, config: AxiosRequestConfig): Promise<unknown> {
    try {
      const response = await firstValueFrom(
        this.httpService.request<unknown>({
          ...config,
          url: `${this.baseUrl}${path}`,
          headers: { ...config.headers, 'X-Internal-Key': this.internalApiKey },
        }),
      );
      return response.data;
    } catch (error) {
      throw this.toGatewayError(error as AxiosError, path);
    }
  }

  /** Downstream response → passed through; timeout → 504; unreachable → 503. */
  private toGatewayError(error: AxiosError, path: string): HttpException {
    if (error.response) {
      return new HttpException(error.response.data ?? error.message, error.response.status);
    }

    if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
      this.logger.error(`chat-service timed out on ${path}: ${error.message}`);
      return new HttpException(
        'Trợ lý trả lời quá lâu, bạn thử lại nhé.',
        HttpStatus.GATEWAY_TIMEOUT,
      );
    }

    this.logger.error(`chat-service unreachable on ${path}: ${error.message}`);
    return new HttpException(
      'Trợ lý đang bận, bạn thử lại sau nhé.',
      HttpStatus.SERVICE_UNAVAILABLE,
    );
  }
}
