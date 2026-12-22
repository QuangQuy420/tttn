// CARD (mock) is decided inside the RabbitMQ handler: the row is created as PAID or FAILED.
// SEPAY (bank transfer) is created as PENDING and becomes PAID when SePay's webhook reports the
// money. Refunds: CARD goes PAID → REFUNDED at once (mock); SEPAY goes PAID → REFUND_PENDING
// until an admin confirms the money was sent back by hand, then → REFUNDED.
export enum PaymentStatus {
  PENDING = 'PENDING',
  PAID = 'PAID',
  FAILED = 'FAILED',
  REFUND_PENDING = 'REFUND_PENDING',
  REFUNDED = 'REFUNDED',
}
