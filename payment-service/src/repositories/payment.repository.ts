import { Injectable } from '@nestjs/common';
import { InjectRepository } from '@nestjs/typeorm';
import { EntityManager, Repository } from 'typeorm';
import { Payment } from '../db/entities/payment.entity';
import { SepayTransaction } from '../db/entities/sepay-transaction.entity';
import { PaymentStatus } from '../db/enums/payment-status.enum';

export interface IncomingTransfer {
  sepayId: number;
  paymentCode: string | null;
  amount: number;
  content: string;
  referenceCode: string | null;
}

export interface TransferResult {
  /** `false` when this SePay transaction was already stored (retry or replay). */
  isNew: boolean;
  /** The matching payment after the transfer was applied; `null` when none matched. */
  payment: Payment | null;
  /** Total received so far for that payment. */
  receivedAmount: number;
}

export interface IPaymentRepository {
  /** Idempotency check (FR3): is there already a stored payment for this order? */
  findByOrderId(orderId: string): Promise<Payment | null>;
  /** Persists a successful outcome (FR1/FR2). */
  createPaid(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    transactionCode: string,
  ): Promise<Payment>;
  /** Persists a failed outcome (FR1/FR2), with a Vietnamese `reason`. */
  createFailed(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    reason: string,
  ): Promise<Payment>;
  /**
   * Moves the order's payment from one status to another in one conditional UPDATE.
   * Returns `false` when no row in status `from` matched.
   */
  changeStatus(
    orderId: string,
    from: PaymentStatus,
    to: PaymentStatus,
  ): Promise<boolean>;
  /** Persists a bank-transfer payment that waits for the customer's money. */
  createPending(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    paymentCode: string,
  ): Promise<Payment>;
  isPaymentCodeTaken(paymentCode: string): Promise<boolean>;
  /** Sum of the transfers received for one payment. */
  getReceivedAmount(paymentId: string): Promise<number>;
  /**
   * Stores one incoming transfer and, in the same transaction, flips the matching PENDING
   * payment to PAID once the transfers received for it cover its amount.
   */
  applyTransfer(transfer: IncomingTransfer): Promise<TransferResult>;
}

@Injectable()
export class TypeOrmPaymentRepository implements IPaymentRepository {
  constructor(
    @InjectRepository(Payment)
    private readonly repo: Repository<Payment>,
  ) {}

  async findByOrderId(orderId: string): Promise<Payment | null> {
    return this.repo.findOne({ where: { orderId } });
  }

  async createPaid(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    transactionCode: string,
  ): Promise<Payment> {
    const payment = this.repo.create({
      orderId,
      userId,
      orderCode,
      amount,
      paymentMethod,
      status: PaymentStatus.PAID,
      transactionCode,
      failureReason: null,
    });
    return this.repo.save(payment);
  }

  async createFailed(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    reason: string,
  ): Promise<Payment> {
    const payment = this.repo.create({
      orderId,
      userId,
      orderCode,
      amount,
      paymentMethod,
      status: PaymentStatus.FAILED,
      transactionCode: null,
      failureReason: reason,
    });
    return this.repo.save(payment);
  }

  async changeStatus(
    orderId: string,
    from: PaymentStatus,
    to: PaymentStatus,
  ): Promise<boolean> {
    const result = await this.repo.update(
      { orderId, status: from },
      { status: to },
    );
    return (result.affected ?? 0) > 0;
  }

  async createPending(
    orderId: string,
    userId: string,
    orderCode: string,
    amount: number,
    paymentMethod: string,
    paymentCode: string,
  ): Promise<Payment> {
    const payment = this.repo.create({
      orderId,
      userId,
      orderCode,
      amount,
      paymentMethod,
      status: PaymentStatus.PENDING,
      transactionCode: null,
      paymentCode,
      failureReason: null,
    });
    return this.repo.save(payment);
  }

  async isPaymentCodeTaken(paymentCode: string): Promise<boolean> {
    return this.repo.existsBy({ paymentCode });
  }

  async getReceivedAmount(paymentId: string): Promise<number> {
    return this.sumTransfers(this.repo.manager, paymentId);
  }

  async applyTransfer(transfer: IncomingTransfer): Promise<TransferResult> {
    return this.repo.manager.transaction(async (manager) => {
      // Locked, so two transfers for the same payment are added up one after the other.
      const payment = transfer.paymentCode
        ? await manager.findOne(Payment, {
            where: { paymentCode: transfer.paymentCode },
            lock: { mode: 'pessimistic_write' },
          })
        : null;

      const inserted = await manager
        .createQueryBuilder()
        .insert()
        .into(SepayTransaction)
        .values({
          sepayId: String(transfer.sepayId),
          paymentId: payment?.id ?? null,
          amount: transfer.amount,
          content: transfer.content,
          referenceCode: transfer.referenceCode,
        })
        .orIgnore()
        .returning('sepay_id')
        .execute();
      const isNew = (inserted.raw as unknown[]).length > 0;

      if (!payment) {
        return { isNew, payment: null, receivedAmount: 0 };
      }

      const receivedAmount = await this.sumTransfers(manager, payment.id);
      if (
        payment.status === PaymentStatus.PENDING &&
        receivedAmount >= payment.amount
      ) {
        payment.status = PaymentStatus.PAID;
        payment.transactionCode =
          transfer.referenceCode ?? `SEPAY-${transfer.sepayId}`;
        await manager.save(payment);
      }
      return { isNew, payment, receivedAmount };
    });
  }

  private async sumTransfers(
    manager: EntityManager,
    paymentId: string,
  ): Promise<number> {
    return (await manager.sum(SepayTransaction, 'amount', { paymentId })) ?? 0;
  }
}
