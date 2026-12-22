import {
  Controller,
  Get,
  Headers,
  HttpCode,
  Param,
  Post,
  RawBodyRequest,
  Req,
  UseGuards,
} from '@nestjs/common';
import { Request } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { RequirePermission } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { UuidPipe } from '../common/uuid.pipe';
import { PaymentsProxyService } from '../services/payments-proxy.service';

/** Bank-transfer (SePay) routes, forwarded to `payment-service` — no logic here. */
@Controller('api')
export class PaymentsController {
  constructor(private readonly paymentsProxyService: PaymentsProxyService) {}

  /**
   * `POST /api/payments/sepay/webhook` — SePay reports a bank transaction.
   * Access: public, no JWT. payment-service checks the HMAC signature over the raw body, so
   * the bytes and both `X-SePay-*` headers are passed on unchanged.
   */
  @Post('payments/sepay/webhook')
  @HttpCode(200)
  sepayWebhook(
    @Req() request: RawBodyRequest<Request>,
    @Headers('x-sepay-signature') signature?: string,
    @Headers('x-sepay-timestamp') timestamp?: string,
  ): Promise<unknown> {
    return this.paymentsProxyService.forwardSepayWebhook(
      request.rawBody ?? Buffer.alloc(0),
      signature,
      timestamp,
    );
  }

  /**
   * `GET /api/orders/:id/transfer-info` — bank account, content and QR of the caller's own
   * bank-transfer order. Access: signed-in (`JwtGuard`); `userId` comes from the JWT.
   */
  @Get('orders/:id/transfer-info')
  @UseGuards(JwtGuard)
  getTransferInfo(
    @Param('id', UuidPipe) id: string,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.paymentsProxyService.getTransferInfo(id, request.user.userId);
  }

  /**
   * `POST /api/admin/orders/:id/confirm-refund` — an admin sent a customer's transfer back.
   * Access: permission `order:manage`.
   */
  @Post('admin/orders/:id/confirm-refund')
  @HttpCode(200)
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  confirmRefund(@Param('id', UuidPipe) id: string): Promise<unknown> {
    return this.paymentsProxyService.confirmRefund(id);
  }
}
