import { ConfigService } from '@nestjs/config';
import { SepayConfig } from '../config/sepay-config';
import { Payment } from '../db/entities/payment.entity';
import { PaymentStatus } from '../db/enums/payment-status.enum';
import { IOrderSagaEventPublisher } from '../repositories/order-saga-event-publisher.repository';
import { IPaymentRepository } from '../repositories/payment.repository';
import { PaymentsService } from './payments.service';
import { SepayTransfer } from './sepay-webhook';

const ACCOUNT = '0123456789';
const ENV: Record<string, string> = {
  SEPAY_WEBHOOK_SECRET: 'secret',
  SEPAY_BANK: 'MBBank',
  SEPAY_ACCOUNT_NUMBER: ACCOUNT,
};

function payment(overrides: Partial<Payment> = {}): Payment {
  return {
    id: 'payment-1',
    orderId: 'order-1',
    userId: 'user-1',
    orderCode: 'ORD-1',
    amount: 500_000,
    paymentMethod: 'SEPAY',
    status: PaymentStatus.PENDING,
    transactionCode: null,
    paymentCode: 'DH12345678',
    failureReason: null,
    createdAt: new Date(),
    updatedAt: new Date(),
    ...overrides,
  };
}

function transfer(overrides: Partial<SepayTransfer> = {}): SepayTransfer {
  return {
    id: 1,
    accountNumber: ACCOUNT,
    subAccount: null,
    code: null,
    content: 'DH12345678',
    transferType: 'in',
    transferAmount: 500_000,
    referenceCode: 'FT1',
    ...overrides,
  };
}

describe('PaymentsService — SEPAY', () => {
  let repository: jest.Mocked<IPaymentRepository>;
  let publisher: jest.Mocked<IOrderSagaEventPublisher>;

  function build(env: Record<string, string> = ENV): PaymentsService {
    const config = {
      get: (key: string) => env[key],
    } as unknown as ConfigService;
    return new PaymentsService(
      repository,
      publisher,
      config,
      new SepayConfig(config),
    );
  }

  function expectNothingPublished(): void {
    expect(publisher.publishPaymentCompleted).not.toHaveBeenCalled();
    expect(publisher.publishPaymentFailed).not.toHaveBeenCalled();
    expect(publisher.publishPaymentRefunded).not.toHaveBeenCalled();
  }

  beforeEach(() => {
    repository = {
      findByOrderId: jest.fn().mockResolvedValue(null),
      createPaid: jest.fn(),
      createFailed: jest.fn().mockResolvedValue(payment()),
      createPending: jest.fn(),
      changeStatus: jest.fn().mockResolvedValue(true),
      isPaymentCodeTaken: jest.fn().mockResolvedValue(false),
      getReceivedAmount: jest.fn().mockResolvedValue(0),
      applyTransfer: jest.fn(),
    };
    publisher = {
      publishPaymentCompleted: jest.fn().mockResolvedValue(undefined),
      publishPaymentFailed: jest.fn().mockResolvedValue(undefined),
      publishPaymentRefunded: jest.fn().mockResolvedValue(undefined),
    };
  });

  describe('processPayment', () => {
    const run = (service: PaymentsService) =>
      service.processPayment('order-1', 'user-1', 'ORD-1', 500_000, 'SEPAY');

    it('stores a PENDING payment with a code and publishes nothing', async () => {
      await run(build());

      expect(repository.createPending).toHaveBeenCalledWith(
        'order-1',
        'user-1',
        'ORD-1',
        500_000,
        'SEPAY',
        expect.stringMatching(/^DH\d{8}$/),
      );
      expectNothingPublished();
    });

    it('does not fail an order that is asked for again while waiting', async () => {
      repository.findByOrderId.mockResolvedValue(payment());

      await run(build());

      expect(repository.createPending).not.toHaveBeenCalled();
      expectNothingPublished();
    });

    it('fails with a clear reason when SePay is not configured', async () => {
      await run(build({}));

      expect(repository.createFailed).toHaveBeenCalledWith(
        'order-1',
        'user-1',
        'ORD-1',
        500_000,
        'SEPAY',
        expect.stringContaining('chưa bật thanh toán chuyển khoản'),
      );
      expect(repository.createPending).not.toHaveBeenCalled();
    });
  });

  describe('handleSepayTransfer', () => {
    it('publishes payment.completed when the payment became PAID', async () => {
      repository.applyTransfer.mockResolvedValue({
        isNew: true,
        payment: payment({
          status: PaymentStatus.PAID,
          transactionCode: 'FT1',
        }),
        receivedAmount: 500_000,
      });

      await build().handleSepayTransfer(transfer());

      expect(repository.applyTransfer).toHaveBeenCalledWith(
        expect.objectContaining({ sepayId: 1, paymentCode: 'DH12345678' }),
      );
      expect(publisher.publishPaymentCompleted).toHaveBeenCalledWith(
        'order-1',
        'payment-1',
        'FT1',
      );
    });

    it('publishes nothing when the money is not enough or matches no payment', async () => {
      repository.applyTransfer
        .mockResolvedValueOnce({
          isNew: true,
          payment: payment(),
          receivedAmount: 100_000,
        })
        .mockResolvedValueOnce({
          isNew: true,
          payment: null,
          receivedAmount: 0,
        });

      const service = build();
      await service.handleSepayTransfer(transfer());
      await service.handleSepayTransfer(transfer({ id: 2 }));

      expectNothingPublished();
    });

    it('ignores outgoing money and other bank accounts', async () => {
      const service = build();
      await service.handleSepayTransfer(transfer({ transferType: 'out' }));
      await service.handleSepayTransfer(transfer({ accountNumber: '999' }));

      expect(repository.applyTransfer).not.toHaveBeenCalled();
    });

    it('rejects when the reply cannot be published, so SePay retries', async () => {
      repository.applyTransfer.mockResolvedValue({
        isNew: true,
        payment: payment({ status: PaymentStatus.PAID }),
        receivedAmount: 500_000,
      });
      publisher.publishPaymentCompleted.mockRejectedValue(new Error('down'));

      await expect(build().handleSepayTransfer(transfer())).rejects.toThrow(
        'down',
      );
    });
  });

  describe('getTransferInfo', () => {
    it('asks for the remaining amount only', async () => {
      repository.findByOrderId.mockResolvedValue(payment());
      repository.getReceivedAmount.mockResolvedValue(200_000);

      const info = await build().getTransferInfo('order-1', 'user-1');

      expect(info).toMatchObject({
        remainingAmount: 300_000,
        transferContent: 'DH12345678',
      });
      const url = new URL(info!.qrUrl);
      expect(url.searchParams.get('amount')).toBe('300000');
      expect(url.searchParams.get('acc')).toBe(ACCOUNT);
      expect(url.searchParams.get('des')).toBe('DH12345678');
    });

    it("hides another user's order", async () => {
      repository.findByOrderId.mockResolvedValue(payment());

      expect(await build().getTransferInfo('order-1', 'user-2')).toBeNull();
    });
  });

  describe('refund', () => {
    it('waits for a manual refund instead of claiming the money was returned', async () => {
      repository.findByOrderId.mockResolvedValue(
        payment({ status: PaymentStatus.PAID }),
      );

      await build().refundPayment('order-1');

      expect(repository.changeStatus).toHaveBeenCalledWith(
        'order-1',
        PaymentStatus.PAID,
        PaymentStatus.REFUND_PENDING,
      );
      expectNothingPublished();
    });

    it('publishes payment.refunded once an admin confirms it', async () => {
      repository.findByOrderId.mockResolvedValue(
        payment({ status: PaymentStatus.REFUND_PENDING }),
      );

      await build().confirmRefund('order-1');

      expect(publisher.publishPaymentRefunded).toHaveBeenCalledWith(
        'order-1',
        'payment-1',
      );
    });

    it('refuses to confirm a refund nobody asked for', async () => {
      repository.findByOrderId.mockResolvedValue(
        payment({ status: PaymentStatus.PAID }),
      );
      repository.changeStatus.mockResolvedValue(false);

      await expect(build().confirmRefund('order-1')).rejects.toThrow(
        'không chờ hoàn tiền',
      );
      expectNothingPublished();
    });
  });
});
