import { HttpService } from '@nestjs/axios';
import {
  HttpException,
  HttpStatus,
  Injectable,
  Logger,
} from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { AxiosError, AxiosResponse } from 'axios';
import { firstValueFrom, Observable } from 'rxjs';
import { AppConfig } from '../config/configuration';

/** Thin HTTP client for `payment-service` (bank transfers only). */
@Injectable()
export class PaymentsProxyService {
  private readonly logger = new Logger(PaymentsProxyService.name);
  private readonly baseUrl: string;

  constructor(
    private readonly httpService: HttpService,
    configService: ConfigService,
  ) {
    this.baseUrl = configService.get<AppConfig>('app')!.paymentServiceUrl;
  }

  /** Sends the body as the received bytes: re-serialising it would break SePay's signature. */
  forwardSepayWebhook(
    rawBody: Buffer,
    signature?: string,
    timestamp?: string,
  ): Promise<unknown> {
    return this.send(
      this.httpService.post(`${this.baseUrl}/payments/sepay/webhook`, rawBody, {
        headers: {
          'Content-Type': 'application/json',
          ...(signature && { 'X-SePay-Signature': signature }),
          ...(timestamp && { 'X-SePay-Timestamp': timestamp }),
        },
      }),
    );
  }

  getTransferInfo(orderId: string, userId: string): Promise<unknown> {
    const order = encodeURIComponent(orderId);
    const user = encodeURIComponent(userId);
    return this.send(
      this.httpService.get(
        `${this.baseUrl}/payments/${order}/users/${user}/transfer-info`,
      ),
    );
  }

  confirmRefund(orderId: string): Promise<unknown> {
    return this.send(
      this.httpService.post(
        `${this.baseUrl}/payments/${encodeURIComponent(orderId)}/confirm-refund`,
      ),
    );
  }

  /** Passes on payment-service's answer; 504 when it timed out, 503 when it is unreachable. */
  private async send(call: Observable<AxiosResponse>): Promise<unknown> {
    try {
      return (await firstValueFrom(call)).data;
    } catch (caught) {
      const error = caught as AxiosError;
      if (error.response) {
        throw new HttpException(
          error.response.data ?? error.message,
          error.response.status,
        );
      }
      this.logger.error(`payment-service call failed: ${error.message}`);
      if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
        throw new HttpException(
          'payment-service không phản hồi kịp thời',
          HttpStatus.GATEWAY_TIMEOUT,
        );
      }
      throw new HttpException(
        'Không thể kết nối tới payment-service',
        HttpStatus.SERVICE_UNAVAILABLE,
      );
    }
  }
}
