# Order Checkout Saga — Event Contract

Event-driven contract for the checkout Saga introduced in
`.planning/2026-07-28-checkout-payment-saga-rabbitmq.md`. This is the spec whoever builds
`payment-service` implements against — it should be enough on its own, without reading
`order-service`'s Java source. Not code-first like `product-service.openapi.yaml`: the contract
is the shared source of truth for `order-service`, `payment-service`, and `product-service`.

## Exchange

| | |
|---|---|
| Name | `order-saga-events` |
| Type | topic |
| Durable | yes |
| Declared by | `order-service` (`OrderSagaEventPublisher`) and `product-service` (`order-saga-event-consumer.repository.ts`) — each asserts it idempotently on startup, whichever service starts first wins, `assertExchange`/`TopicExchange` are no-ops if it already exists with matching settings |

This is a separate exchange from the existing `product-events` topic exchange (catalog
`product.updated`/`product.deleted` notifications, see `infra/contracts/product-events.md` and
`infra/docs/adr/0002-event-bus-selection.md`) — the checkout saga is kept a distinct bounded
concern from catalog-change notifications.

## Message envelope

Every message body is JSON. The routing key travels as the AMQP message's routing key (not
duplicated inside the body). Every message carries at minimum:

```json
{
  "orderId": "<uuid>",
  "occurredAt": "<ISO-8601 local timestamp, no zone offset — e.g. 2026-07-28T10:15:30, treat as server local time, not UTC>"
}
```

`orderId` is the saga's correlation id — every consumer uses it to look up the order and act on
its **current** status, not to blindly trust the message implies the order is still in the state
it was in when the message was published (see "Delivery guarantees" below).

## Routing keys — who publishes, who consumes

| Routing key | Publisher | Consumer | Purpose |
|---|---|---|---|
| `stock.reserve.requested` | order-service | product-service | Reserve stock for every line item of a newly created order, all-or-nothing. |
| `stock.reserved` | product-service | order-service | Every item was reserved successfully. |
| `stock.reserve.rejected` | product-service | order-service | At least one item was short on stock — nothing was reserved. |
| `payment.create.requested` | order-service | payment-service | Ask payment-service to create/process a payment for this order. |
| `payment.completed` | payment-service | order-service, product-service | Payment succeeded; order-service confirms the order while product-service commits the stock reservation. |
| `payment.failed` | payment-service | order-service | Payment failed, was declined, or errored. |
| `stock.release.requested` | order-service | product-service | Compensating step: give back stock already reserved (payment failed, or the order was cancelled — by the customer or an admin — while `PENDING`/`AWAITING_PAYMENT`). |
| `payment.refund.requested` | order-service | payment-service | Refund a paid order: a `CONFIRMED` order was cancelled, or `payment.completed` arrived after the order was cancelled. |
| `payment.refunded` | payment-service | order-service | The payment was refunded (mock — no money moves). |
| `stock.restock.requested` | order-service | product-service | Put the stock of a cancelled paid order back on sale (sent together with `payment.refund.requested`). |

`payment-service` is the only consumer of `payment.create.requested`/`payment.refund.requested`
and the only publisher of `payment.completed`/`payment.failed`/`payment.refunded` — it has no
other role in this saga (it never touches stock messages). Because `order-saga-events` is a topic exchange, its `payment.completed` publication
is fanned out to the separate order-service and product-service queues.

## Payload per routing key

### `stock.reserve.requested` (order-service → product-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:15:30",
  "items": [
    { "variantId": "b1a2c3d4-0000-0000-0000-000000000010", "quantity": 2 }
  ]
}
```
- `items`: one entry per distinct order line, `variantId` (uuid) + `quantity` (integer > 0).

### `stock.reserved` (product-service → order-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:16:01"
}
```
- No `items` field — order-service already holds its own copy of the order's line items and
  re-derives them from there when it needs to build a `stock.release.requested` payload (e.g.
  cancelling an order that just got a late `stock.reserved` reply). This message is purely a
  correlation signal ("this order id's reservation succeeded"), not a data payload.

### `stock.reserve.rejected` (product-service → order-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:16:01",
  "reason": "Không đủ hàng cho biến thể \"Gọng kính Ray-Ban RB2140 - Đen - Size 52\" (còn 1, cần 2)"
}
```
- `reason`: a human-readable string, **in Vietnamese** — it is recorded on
  `OrderStatusHistory` and is meant to eventually reach the customer through `web` (project-wide
  convention: all user-facing text is Vietnamese, see root `CLAUDE.md`). Names the specific short
  item the same way the superseded `2026-07-20-stock-reservation.md` plan's error messages did.

### `payment.create.requested` (order-service → payment-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:16:01",
  "userId": "a9b8c7d6-0000-0000-0000-000000000099",
  "orderCode": "ORD-20260728-0001",
  "amount": 1250000.00,
  "paymentMethod": "CARD"
}
```
- Same fields `CreatePaymentRequest` (the synchronous DTO this replaces,
  `order-service/src/main/java/com/tttn/orderservice/dto/request/CreatePaymentRequest.java`)
  already carries: `orderId`, `userId`, `orderCode`, `amount` (decimal, total order amount),
  `paymentMethod` (string — still a generic, free-form field on the wire, not a closed enum).
- `payment-service` accepts `"CARD"` (mock, answered at once) and `"SEPAY"` (bank transfer: **no
  reply until the customer's money arrives**; order-service cancels the order after its
  `payment_deadline` + 2 minutes, and a repeated request while waiting is ignored). Any other value
  (including the retired `"COD"`/`"BANK_TRANSFER"`) is treated as an unsupported method and fails
  immediately with a Vietnamese reason naming it.

### `payment.completed` (payment-service → order-service, product-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:17:45",
  "paymentId": "c4d5e6f7-0000-0000-0000-000000000042",
  "transactionCode": "TXN-000042"
}
```
- `paymentId` (uuid) and `transactionCode` (string) are saved onto the order (mirrors
  `PaymentCreationResponse.paymentId`/`.transactionCode`). Product-service only requires
  `orderId`; it gets the affected variants and quantities from its own stock-reservation rows,
  rather than accepting line items from this event. Payment status itself is implied by the
  routing key (`payment.completed` ⇒ `PaymentStatus.PAID`, `payment.refunded` ⇒
  `PaymentStatus.REFUNDED`) — not repeated in the body.
- **Late payment:** `payment.completed` for an order that is already `CANCELLED` (cancelled while
  the payment was in flight) stores `paymentId`/`transactionCode`, sets `paymentStatus=PAID` and
  enqueues `payment.refund.requested` + `stock.restock.requested` (product-service may already
  have committed the stock on this same event). Only the delivery that flips the payment to `PAID`
  enqueues them; a redelivery on a `PAID`/`REFUNDED` order changes nothing.

### `payment.failed` (payment-service → order-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:17:45",
  "reason": "Thanh toán bị từ chối bởi ngân hàng phát hành thẻ"
}
```
- `reason`: human-readable, **in Vietnamese** — same convention as `stock.reserve.rejected`.

### `stock.release.requested` (order-service → product-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T10:17:45",
  "items": [
    { "variantId": "b1a2c3d4-0000-0000-0000-000000000010", "quantity": 2 }
  ]
}
```
- `items`: same shape as `stock.reserve.requested` — order-service resends the item list it
  already holds locally so product-service's consumer does not need to re-derive it. This is
  fire-and-forget: product-service publishes nothing back for this routing key.

### `payment.refund.requested` (order-service → payment-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T11:02:10",
  "reason": "Thanh toán đến sau khi đơn hàng đã bị hủy"
}
```
- Sent when a `CONFIRMED` order is cancelled (customer or admin: the order becomes `CANCELLED`,
  `paymentStatus` stays `PAID` until the reply), or on a late payment (see `payment.completed`).
- `reason`: human-readable, **in Vietnamese**; payment-service only logs it.
- payment-service: `PAID` → `REFUNDED`, then publishes `payment.refunded`. A `SEPAY` payment goes
  to `REFUND_PENDING` instead and is answered only once an admin confirms the money was sent back.
  An already `REFUNDED`
  payment just re-publishes `payment.refunded`; a `FAILED` or missing payment has nothing to
  refund — logged and acked, no reply.

### `payment.refunded` (payment-service → order-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T04:02:12.345Z",
  "paymentId": "c4d5e6f7-0000-0000-0000-000000000042"
}
```
- `occurredAt` here is UTC ISO-8601 with a trailing `Z` (`Date.toISOString()`), like every
  message payment-service publishes (`payment.completed` / `payment.failed` too).
- order-service sets `paymentStatus` `PAID` → `REFUNDED` (saga log `PAYMENT_REFUNDED`). A
  duplicate (already `REFUNDED`) or a payment that is not `PAID` is logged and ignored.

### `stock.restock.requested` (order-service → product-service)
```json
{
  "orderId": "3e2f9c2a-1234-4a5b-8c6d-000000000001",
  "occurredAt": "2026-07-28T11:02:10"
}
```
- No `items`: like `payment.completed`, product-service works from its own reservation rows of
  the order. In one transaction `COMMITTED` rows → `RESTOCKED` (`quantity` added back to the
  variant, also for a variant soft-deleted since) and rows still `RESERVED` (the cancel raced
  ahead of the commit) → `RELEASED`. No such rows → no-op, so duplicates are safe. A later
  `payment.completed` then finds no `RESERVED` rows and commits nothing. Fire-and-forget: no reply.

## Delivery guarantees consumers must assume

- **At-least-once, possibly duplicated.** RabbitMQ can redeliver a message (e.g. after a consumer
  crash before ack). Every consumer must be idempotent: check the order's/reservation's *current*
  status before acting, not just react to "a message of this type arrived." A repeat
  `stock.reserve.requested` for an order that already has a `RESERVED` row re-sends
  `stock.reserved`, not a double reservation; one whose rows are already `COMMITTED`, `RELEASED`
  or `RESTOCKED` is logged and ignored (no new reservation). For a `RESERVED` reservation, either
  `payment.completed` commits it (`RESERVED` → `COMMITTED`) or `stock.release.requested` releases
  it (`RESERVED` → `RELEASED`); only one transition may win. A duplicate `payment.completed`, or a
  late/duplicate `stock.release.requested` after `COMMITTED`, is a safe no-op — a `COMMITTED`
  reservation only comes back through `stock.restock.requested` (`COMMITTED` → `RESTOCKED`).
- **Possibly out of order relative to a user action.** A customer can cancel an order the instant
  after `stock.reserve.requested` is sent, before the `stock.reserved`/`stock.reserve.rejected`
  reply arrives. A late `stock.reserved` for an order already `CANCELLED` must trigger
  `stock.release.requested`, not silently advance the order.
- **A broker outage must never crash a publisher or consumer.** Every publish/consume failure is
  caught, logged, and retried in the background — mirroring
  `product-service/src/repositories/product-event-publisher.repository.ts`'s connect-with-retry /
  reconnect style. On order-service's side the retry is the transactional outbox below: a publish
  that fails stays in the outbox and is retried with backoff, it never fails the business call.
  product-service and payment-service publish their replies as persistent messages on a confirm
  channel and ack a request only after the broker confirmed the reply; a reply that cannot be
  published nacks the request with requeue (redelivered — note the quorum `delivery-limit` 10).
  Both consumers wait 3 s before any nack-with-requeue, so a short outage does not burn the
  delivery limit in milliseconds.
- **order-service produces every saga event through a transactional outbox.**
  `stock.reserve.requested`, `payment.create.requested`, `stock.release.requested`,
  `payment.refund.requested` and `stock.restock.requested` are first
  inserted into order-service's `outbox_events` table **in the same DB transaction** as the order
  change that produced them, then a background relay (`OutboxRelay`, polls every ~1s, batches of
  50, `FOR UPDATE SKIP LOCKED`) publishes them with publisher confirms. So:
  - an event is published if and only if its order change committed (a rolled-back checkout
    publishes nothing);
  - a row is marked `SENT` only after the broker acks it; a nack, confirm timeout, unroutable
    (returned) message or connection error retries with backoff 1s, 2s, 4s… capped at 60s, and
    after 20 attempts the row becomes `FAILED` and a WARN `OUTBOX_FAILED` saga log is written;
  - **except** `payment.refund.requested` and `stock.restock.requested`: these rows are never
    given up — at 20 attempts they stay `PENDING`, retried every 60s, and one WARN
    `OUTBOX_FAILED` saga log is written (both consumers are idempotent, so this is safe);
  - **checkout no longer fails when RabbitMQ is down** — it returns 201 with the order `PENDING`,
    and the saga continues once the broker is back (eventual consistency). Events can reach
    consumers ~1s (one relay poll) after the order change, or later during an outage;
  - every message carries AMQP `messageId` = the outbox row id (same id on every retry of that
    row), `contentType: application/json` and a `timestamp`. The JSON body and routing key are
    exactly the payloads documented above — consumers keep reading only the body.
  - Delivery stays **at-least-once**: a message acked by the broker whose `SENT` update then fails
    to commit is sent again. `SagaReconciliationJob` also re-enqueues a new row (new `messageId`)
    for an order still stuck after its threshold, so duplicates with different `messageId`s are
    possible — consumers must stay idempotent on `orderId` + current status as described above.
    Reconciliation skips orders that still have a `PENDING` outbox row, so a long broker outage
    does not make it auto-cancel orders the outbox is still going to deliver (pending
    `payment.refund.requested`/`stock.restock.requested` rows are ignored for this check).

## Checkout idempotency (order-service HTTP API)

`POST /api/v1/users/{userId}/checkout` (via the gateway: `POST /api/orders/checkout`) accepts an
optional `Idempotency-Key` request header (the web client sends a UUID per checkout attempt and
reuses it when the user retries the same content):

- Same key + same request body within **24 hours** → no new order; the response is the stored
  response of the first request (same `orderId`, status 201) plus the response header
  `Idempotent-Replayed: true`. The replayed body is a snapshot from the first request, so
  `orderStatus`/`paymentStatus` in it may be older than the live order — read the order to get its
  current state.
- Two concurrent requests with the same key → still one order; the loser gets the winner's
  response (replayed).
- Same key + a different body (any field: items, receiver, address, note, payment method,
  expected prices) → **409** `"Idempotency-Key đã được dùng cho một yêu cầu khác"`.
- Key longer than 100 characters → **400**.
- No header → checkout runs as before (not idempotent; a warning is logged).
- Keys are scoped per user and expire after 24h; expired keys are deleted by an hourly job.

## Queues (for reference — each service owns/declares its own)

- **product-service** declares one durable queue bound to `stock.reserve.requested`,
  `stock.release.requested`, `payment.completed`, and `stock.restock.requested`.
- **order-service** declares one durable queue bound to `stock.reserved`,
  `stock.reserve.rejected`, `payment.completed`, `payment.failed`, and `payment.refunded`.
- **payment-service** declares one durable queue bound to `payment.create.requested` and
  `payment.refund.requested`, and publishes `payment.completed`/`payment.failed`/`payment.refunded`
  back onto the `order-saga-events` exchange (not a queue/exchange of its own) so the
  order-service and product-service bindings pick them up.

Each service is responsible for declaring and binding its own queue — this contract only fixes
the exchange name/type and the routing keys/payloads flowing through it, not each service's
internal queue name.
