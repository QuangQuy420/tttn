import { randomInt } from 'crypto';
import { ConflictException, Inject, Injectable, Logger } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';
import { PAYMENT_CODE_DIGITS, SepayConfig } from '../config/sepay-config';
import { Payment } from '../db/entities/payment.entity';
import { PaymentStatus } from '../db/enums/payment-status.enum';
import { IPaymentRepository } from '../repositories/payment.repository';
import { IOrderSagaEventPublisher } from '../repositories/order-saga-event-publisher.repository';
import { findPaymentCode, SepayTransfer } from './sepay-webhook';
import {
  PAYMENT_REPOSITORY,
  ORDER_SAGA_EVENT_PUBLISHER,
} from '../repositories/tokens';

const CARD_METHOD = 'CARD';
const SEPAY_METHOD = 'SEPAY';
const SEPAY_NOT_CONFIGURED_REASON =
  'Cửa hàng chưa bật thanh toán chuyển khoản, vui lòng chọn phương thức khác';
const QR_IMAGE_URL = 'https://vietqr.app/img';
const DEFAULT_MIN_CARD_AMOUNT = 1_000_000;

/** What the customer needs to pay a SEPAY order by bank transfer. */
export interface TransferInfo {
  status: PaymentStatus;
  amount: number;
  receivedAmount: number;
  remainingAmount: number;
  bank: string;
  accountNumber: string;
  accountHolder: string | null;
  transferContent: string;
  qrUrl: string;
}

/**
 * Orchestrates the checkout saga's payment step for `OrderSagaEventConsumer`:
 * `payment.create.requested` in, `payment.completed`/`payment.failed` out, plus the cancel
 * flow's mock refund: `payment.refund.requested` in, `payment.refunded` out. Two methods:
 *  - `CARD` is a mock: a fixed rule (FR1) decides the outcome at once.
 *  - `SEPAY` is a real bank transfer: the payment waits as PENDING and SePay's webhook
 *    (`handleSepayTransfer`) completes it. Its refunds are sent by hand (`confirmRefund`).
 * Thin — delegates persistence to `IPaymentRepository` and idempotency bookkeeping is just "does a
 * row already exist for this order id", and replies via `IOrderSagaEventPublisher`.
 *
 * A failed reply publish rejects out of these methods (the row stays stored), so the consumer
 * nacks-with-requeue and the redelivered request re-publishes the stored outcome.
 */
@Injectable()
export class PaymentsService {
  private readonly logger = new Logger(PaymentsService.name);
  private readonly minCardAmount: number;

  constructor(
    @Inject(PAYMENT_REPOSITORY)
    private readonly paymentRepository: IPaymentRepository,
    @Inject(ORDER_SAGA_EVENT_PUBLISHER)
    private readonly sagaPublisher: IOrderSagaEventPublisher,
    private readonly configService: ConfigService,
    private readonly sepayConfig: SepayConfig,
  ) {
    this.minCardAmount =
      this.configService.get<number>('PAYMENT_MIN_CARD_AMOUNT') ??
      DEFAULT_MIN_CARD_AMOUNT;
  }

  /**
   * Handles `payment.create.requested` (AC1-AC4). Idempotent (FR3): a duplicate request for
   * an order that already has a stored payment skips re-deciding the outcome and just
   * re-publishes the stored reply, so a caller that missed the first reply can still
   * progress without a second row or a flipped outcome.
   */
  async processPayment(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
  ): Promise<void> {
    const existing = await this.paymentRepository.findByOrderId(orderId);
    if (existing) {
      this.logger.warn(
        `Duplicate payment.create.requested for order ${orderId} — payment is already stored (${existing.status})`,
      );
      await this.republish(existing);
      return;
    }

    if (paymentMethod === SEPAY_METHOD && this.sepayConfig.isConfigured) {
      // No reply yet: the saga goes on when SePay's webhook reports the money.
      await this.paymentRepository.createPending(
        orderId,
        userId,
        orderCode,
        amount,
        paymentMethod,
        await this.newPaymentCode(),
      );
      return;
    }

    if (paymentMethod !== CARD_METHOD) {
      const reason =
        paymentMethod === SEPAY_METHOD
          ? SEPAY_NOT_CONFIGURED_REASON
          : `Phương thức thanh toán không được hỗ trợ: ${paymentMethod}`;
      const payment = await this.paymentRepository.createFailed(
        orderId,
        userId,
        orderCode,
        amount,
        paymentMethod,
        reason,
      );
      await this.sagaPublisher.publishPaymentFailed(
        orderId,
        payment.failureReason ?? reason,
      );
      return;
    }

    if (amount >= this.minCardAmount) {
      const transactionCode = `TXN-${Date.now()}`;
      const payment = await this.paymentRepository.createPaid(
        orderId,
        userId,
        orderCode,
        amount,
        paymentMethod,
        transactionCode,
      );
      await this.sagaPublisher.publishPaymentCompleted(
        orderId,
        payment.id,
        payment.transactionCode ?? transactionCode,
      );
      return;
    }

    const reason = `Số tiền thanh toán dưới hạn mức tối thiểu (tối thiểu ${this.minCardAmount.toLocaleString('vi-VN')} ₫)`;
    const payment = await this.paymentRepository.createFailed(
      orderId,
      userId,
      orderCode,
      amount,
      paymentMethod,
      reason,
    );
    await this.sagaPublisher.publishPaymentFailed(
      orderId,
      payment.failureReason ?? reason,
    );
  }

  /**
   * Handles `payment.refund.requested`. CARD (mock — no money moves): PAID → REFUNDED, then
   * publishes `payment.refunded`. SEPAY: SePay cannot send money back, so the payment only
   * becomes REFUND_PENDING and nothing is published until `confirmRefund`. Idempotent: an
   * already-REFUNDED payment just re-publishes; a PENDING, FAILED or missing payment has
   * nothing to refund and is only logged.
   */
  async refundPayment(orderId: string, reason?: string): Promise<void> {
    const existing = await this.paymentRepository.findByOrderId(orderId);
    if (!existing) {
      this.logger.warn(
        `payment.refund.requested for order ${orderId} but no payment is stored — nothing to refund`,
      );
      return;
    }
    if (
      existing.status === PaymentStatus.FAILED ||
      existing.status === PaymentStatus.PENDING
    ) {
      this.logger.warn(
        `payment.refund.requested for order ${orderId} but its payment is ${existing.status} — nothing to refund`,
      );
      return;
    }
    if (
      existing.paymentMethod === SEPAY_METHOD &&
      existing.status !== PaymentStatus.REFUNDED
    ) {
      await this.paymentRepository.changeStatus(
        orderId,
        PaymentStatus.PAID,
        PaymentStatus.REFUND_PENDING,
      );
      this.logger.warn(
        `Payment ${existing.id} for order ${orderId} must be refunded by hand (bank transfer)`,
      );
      return;
    }
    if (existing.status === PaymentStatus.PAID) {
      // Conditional PAID → REFUNDED; `false` means a concurrent delivery already flipped it,
      // which is still REFUNDED, so publishing below is correct either way.
      const flipped = await this.paymentRepository.changeStatus(
        orderId,
        PaymentStatus.PAID,
        PaymentStatus.REFUNDED,
      );
      if (flipped) {
        this.logger.log(
          `Refunded payment ${existing.id} for order ${orderId} (mock)${reason ? `: ${reason}` : ''}`,
        );
      } else {
        this.logger.warn(
          `Payment ${existing.id} for order ${orderId} was already refunded by a concurrent delivery — re-publishing payment.refunded`,
        );
      }
    } else {
      this.logger.warn(
        `Duplicate payment.refund.requested for order ${orderId} — already refunded, re-publishing payment.refunded`,
      );
    }
    await this.sagaPublisher.publishPaymentRefunded(orderId, existing.id);
  }

  /**
   * Applies one verified SePay webhook. Money can only complete a payment whose code is in the
   * transfer content, once the total received covers the amount. Rejects when the reply cannot
   * be published, so SePay retries; a retry finds the payment PAID and publishes again.
   */
  async handleSepayTransfer(transfer: SepayTransfer): Promise<void> {
    if (transfer.transferType !== 'in') {
      return;
    }
    const account = this.sepayConfig.accountNumber;
    if (transfer.accountNumber !== account && transfer.subAccount !== account) {
      this.logger.warn(
        `SePay transaction ${transfer.id} is for another bank account — ignored`,
      );
      return;
    }

    const { isNew, payment, receivedAmount } =
      await this.paymentRepository.applyTransfer({
        sepayId: transfer.id,
        paymentCode: findPaymentCode(
          transfer,
          this.sepayConfig.codePrefix,
          PAYMENT_CODE_DIGITS,
        ),
        amount: transfer.transferAmount,
        content: transfer.content,
        referenceCode: transfer.referenceCode,
      });

    if (!payment) {
      this.logger.warn(
        `SePay transaction ${transfer.id} matches no payment — stored for manual checking`,
      );
      return;
    }
    if (!isNew) {
      this.logger.log(`SePay transaction ${transfer.id} was already processed`);
    }
    if (payment.status === PaymentStatus.PAID) {
      // Also for a repeated webhook: the first reply may have been lost.
      await this.sagaPublisher.publishPaymentCompleted(
        payment.orderId,
        payment.id,
        payment.transactionCode ?? '',
      );
    } else if (payment.status === PaymentStatus.PENDING) {
      this.logger.warn(
        `Payment ${payment.id} received ${receivedAmount} of ${payment.amount} — still waiting`,
      );
    }
  }

  /** Bank account, content and QR of the user's own SEPAY order; `null` when there is none. */
  async getTransferInfo(
    orderId: string,
    userId: string,
  ): Promise<TransferInfo | null> {
    const payment = await this.paymentRepository.findByOrderId(orderId);
    if (!payment || payment.userId !== userId || !payment.paymentCode) {
      return null;
    }
    const receivedAmount = await this.paymentRepository.getReceivedAmount(
      payment.id,
    );
    const remainingAmount = Math.max(payment.amount - receivedAmount, 0);
    const { bank, accountNumber, accountHolder, contentPrefix } =
      this.sepayConfig;
    const transferContent = [contentPrefix, payment.paymentCode]
      .filter(Boolean)
      .join(' ');
    const query = new URLSearchParams({
      acc: accountNumber,
      bank,
      amount: String(Math.ceil(remainingAmount)),
      des: transferContent,
      template: 'compact',
    });
    return {
      status: payment.status,
      amount: payment.amount,
      receivedAmount,
      remainingAmount,
      bank,
      accountNumber,
      accountHolder: accountHolder || null,
      transferContent,
      qrUrl: `${QR_IMAGE_URL}?${query.toString()}`,
    };
  }

  /**
   * An admin confirms the money of a SEPAY payment was sent back: REFUND_PENDING → REFUNDED,
   * then `payment.refunded`. Repeating it on a REFUNDED payment just re-publishes.
   */
  async confirmRefund(orderId: string): Promise<Payment | null> {
    const payment = await this.paymentRepository.findByOrderId(orderId);
    if (!payment) {
      return null;
    }
    if (payment.status !== PaymentStatus.REFUNDED) {
      const flipped = await this.paymentRepository.changeStatus(
        orderId,
        PaymentStatus.REFUND_PENDING,
        PaymentStatus.REFUNDED,
      );
      if (!flipped) {
        throw new ConflictException('Đơn hàng này không chờ hoàn tiền');
      }
    }
    await this.sagaPublisher.publishPaymentRefunded(orderId, payment.id);
    return { ...payment, status: PaymentStatus.REFUNDED };
  }

  /** `GET /payments/:orderId` (FR4). Returns `null` if no payment has been processed yet. */
  async getByOrderId(orderId: string): Promise<Payment | null> {
    return this.paymentRepository.findByOrderId(orderId);
  }

  /**
   * Re-publishes a previously stored outcome (FR3) — never re-decides it. A REFUNDED payment
   * re-publishes `payment.refunded` (never a fake `payment.failed`). A payment still waiting
   * for the customer's transfer, or for a manual refund, has no outcome to publish.
   */
  private async republish(payment: Payment): Promise<void> {
    if (
      payment.status === PaymentStatus.PENDING ||
      payment.status === PaymentStatus.REFUND_PENDING
    ) {
      return;
    }
    if (payment.status === PaymentStatus.PAID) {
      await this.sagaPublisher.publishPaymentCompleted(
        payment.orderId,
        payment.id,
        payment.transactionCode ?? '',
      );
    } else if (payment.status === PaymentStatus.REFUNDED) {
      await this.sagaPublisher.publishPaymentRefunded(
        payment.orderId,
        payment.id,
      );
    } else {
      await this.sagaPublisher.publishPaymentFailed(
        payment.orderId,
        payment.failureReason ?? '',
      );
    }
  }

  /** A code no other payment uses; the unique constraint still guards against a race. */
  private async newPaymentCode(): Promise<string> {
    let code: string;
    do {
      const digits = String(randomInt(10 ** PAYMENT_CODE_DIGITS));
      code = `${this.sepayConfig.codePrefix}${digits.padStart(PAYMENT_CODE_DIGITS, '0')}`;
    } while (await this.paymentRepository.isPaymentCodeTaken(code));
    return code;
  }
}
