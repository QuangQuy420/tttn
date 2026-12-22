package com.tttn.orderservice.scheduling;

import com.tttn.orderservice.dto.response.ReconciliationSettingsResponse;
import com.tttn.orderservice.entity.Order;
import com.tttn.orderservice.entity.OrderStatusHistory;
import com.tttn.orderservice.enums.OrderStatus;
import com.tttn.orderservice.enums.OutboxStatus;
import com.tttn.orderservice.enums.SagaLogLevel;
import com.tttn.orderservice.enums.SagaLogService;
import com.tttn.orderservice.enums.SagaLogStage;
import com.tttn.orderservice.messaging.OrderSagaEventPublisher;
import com.tttn.orderservice.messaging.OrderSagaRoutingKeys;
import com.tttn.orderservice.repository.OrderRepository;
import com.tttn.orderservice.repository.OutboxEventRepository;
import com.tttn.orderservice.service.OrderSagaLogService;
import com.tttn.orderservice.service.ReconciliationSettingsService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.time.Duration;
import java.time.LocalDateTime;
import java.util.List;
import java.util.UUID;
import java.util.function.Consumer;

/**
 * Periodically detects checkout-saga orders stuck mid-flight because a best-effort publish
 * silently failed (see plan {@code 2026-08-01-checkout-saga-reconciliation-job.md}, FR1-FR9):
 * <ul>
 *   <li>{@code PENDING} orders that never got a {@code stock.reserved}/{@code stock.reserve.rejected}
 *   reply — resends {@code stock.reserve.requested}.</li>
 *   <li>{@code AWAITING_PAYMENT} orders that never got a {@code payment.completed}/
 *   {@code payment.failed} reply — resends {@code payment.create.requested}.</li>
 *   <li>{@code CANCELLED} orders with {@code stockReleasePending = true} — resends
 *   {@code stock.release.requested}.</li>
 * </ul>
 * Resending is safe without extra guards on this side because product-service/payment-service's
 * existing idempotency checks ({@code hasReservedForOrder}, {@code markReleasedIfReserved},
 * {@code PaymentsService.findByOrderId}) absorb duplicate sends (FR9/AC3/AC4/AC7) — this job
 * never re-decides a business outcome itself (FR8), it only resends the exact message that
 * should already have gone out.
 *
 * <p>Each order is processed in its own transaction and try/catch so one order's failure (e.g.
 * an optimistic-lock conflict) never stops the run (NFR4). An order that has been retried
 * {@code max-attempts} times without escaping its stuck state is marked
 * {@code reconciliationExhausted} and skipped by the stuck-order pass on all future runs
 * (FR6/AC6; a still-pending stock release of such an order keeps being re-sent) — see
 * {@link #markExhausted} for what happens to it at that point (cancel + release, not just a
 * warning log — this intentionally goes beyond the original plan's FR6, which called for no
 * auto-cancel; kept here to avoid leaking reserved stock forever, see that method's javadoc).
 *
 * <p>Note on retry cadence: because every processed attempt (successful publish or not) bumps
 * {@code lastReconciliationAttemptAt = now}, an order only becomes "stuck" again after another
 * full {@code stuckThresholdMinutes} has passed — so the effective resend cadence follows that
 * setting, not the job's own wake-up frequency. This is intentional (see plan's Risks &amp;
 * dependencies), not an off-by-one bug.
 *
 * <p>Live settings: {@code intervalMs}, {@code stuckThresholdMinutes} and {@code maxAttempts} used
 * to be static {@code @Value}-injected config, read once at startup. They now come from
 * {@link ReconciliationSettingsService#get()}, re-read on every wake-up. The method itself always
 * wakes up every 10 seconds ({@code fixedDelay = 10000}), but only actually runs the reconciliation
 * logic once at least {@code intervalMs} has elapsed since the previous real run — see
 * {@link #lastRunAt} — so an admin-saved change to {@code intervalMs} takes effect on the next
 * wake-up after the save, without an order-service restart.
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class SagaReconciliationJob {

    private static final List<OrderStatus> STUCK_STATUSES =
            List.of(OrderStatus.PENDING, OrderStatus.AWAITING_PAYMENT);

    // Extra time after a bank-transfer deadline: a transfer made in the last seconds still needs
    // a moment to be reported by the bank.
    private static final int TRANSFER_GRACE_MINUTES = 2;

    private final OrderRepository orderRepository;
    private final OrderSagaEventPublisher orderSagaEventPublisher;
    private final OrderSagaLogService orderSagaLogService;
    private final ReconciliationSettingsService reconciliationSettingsService;
    private final OutboxEventRepository outboxEventRepository;
    private final PlatformTransactionManager transactionManager;

    // Set to "now" at the end of every tick that actually runs the reconciliation logic (never on
    // a tick that gets skipped) — see reconcile()'s elapsed-time check just below. volatile
    // because @Scheduled tasks run on a Spring task-scheduler thread that isn't necessarily the
    // same thread every time.
    private volatile LocalDateTime lastRunAt;

    // No @Transactional on the run: each order is re-loaded and processed in its own transaction
    // (inOrderTransaction), so an optimistic-lock conflict (Order.@Version) — which surfaces at
    // flush/commit and marks the transaction rollback-only — only skips that one order until the
    // next run instead of rolling back the whole run. The per-order transaction also keeps the
    // Hibernate session open for order.getItems() (a lazy collection) when an order is resent.
    //
    // fixedDelay is now a fixed 10-second wake-up, no longer tied to the configurable interval —
    // the actual "did enough time pass" decision happens below, against the live intervalMs read
    // from ReconciliationSettingsService, so a saved change takes effect within ~10s without a
    // restart (NFR1/AC3).
    @Scheduled(fixedDelay = 10000)
    public void reconcile() {
        ReconciliationSettingsResponse settings = reconciliationSettingsService.get();

        LocalDateTime now = LocalDateTime.now();
        boolean intervalElapsed = lastRunAt == null
                || !lastRunAt.plus(Duration.ofMillis(settings.intervalMs())).isAfter(now);

        if (!intervalElapsed) {
            return;
        }

        lastRunAt = now;

        int stuckThresholdMinutes = settings.stuckThresholdMinutes();
        int maxAttempts = settings.maxAttempts();

        reconcileStuckOrders(stuckThresholdMinutes, maxAttempts);
        reconcileUnconfirmedStockReleases(stuckThresholdMinutes, maxAttempts);
    }

    private void reconcileStuckOrders(int stuckThresholdMinutes, int maxAttempts) {
        List<Order> candidates = orderRepository
                .findByStatusInAndReconciliationExhaustedFalse(STUCK_STATUSES);

        for (Order candidate : candidates) {
            try {
                inOrderTransaction(candidate.getId(), order -> {
                    // Re-checked on the fresh row: a saga reply may have moved it meanwhile.
                    if (STUCK_STATUSES.contains(order.getStatus())
                            && !order.isReconciliationExhausted()) {
                        processStuckOrder(order, stuckThresholdMinutes, maxAttempts);
                    }
                });
            } catch (Exception exception) {
                log.error(
                        "SagaReconciliationJob: lỗi khi xử lý đơn hàng {} (trạng thái {}): {}",
                        candidate.getId(),
                        candidate.getStatus(),
                        exception.getMessage(),
                        exception
                );
            }
        }
    }

    private void processStuckOrder(Order order, int stuckThresholdMinutes, int maxAttempts) {
        if (order.getStatus() == OrderStatus.AWAITING_PAYMENT
                && order.getPaymentDeadline() != null) {
            processTransferOrder(order, stuckThresholdMinutes);
            return;
        }

        if (!isStuck(order, stuckThresholdMinutes)) {
            return;
        }

        if (hasPendingOutboxEvent(order)) {
            return;
        }

        if (order.getReconciliationAttempts() >= maxAttempts) {
            markExhausted(order, maxAttempts);
            return;
        }

        boolean resent = resendStuckOrderEvent(order);

        SagaLogService targetService = order.getStatus() == OrderStatus.PENDING
                ? SagaLogService.PRODUCT_SERVICE
                : SagaLogService.PAYMENT_SERVICE;

        bumpAttempt(order, resent, targetService);
    }

    // A bank-transfer order is not stuck: it waits for the customer. Until the deadline the payment
    // request is only repeated, without using up attempts — payment-service ignores it while the
    // money is missing, and answers again if its payment.completed was lost.
    private void processTransferOrder(Order order, int stuckThresholdMinutes) {
        if (hasPendingOutboxEvent(order)) {
            return;
        }

        LocalDateTime cancelAfter =
                order.getPaymentDeadline().plusMinutes(TRANSFER_GRACE_MINUTES);

        if (LocalDateTime.now().isAfter(cancelAfter)) {
            cancelUnpaidTransferOrder(order);
            return;
        }

        if (isStuck(order, stuckThresholdMinutes) && resendStuckOrderEvent(order)) {
            order.setLastReconciliationAttemptAt(LocalDateTime.now());
            orderRepository.save(order);
        }
    }

    // Money that still arrives after this is handled as a late payment (refund) by
    // OrderSagaEventListener.
    private void cancelUnpaidTransferOrder(Order order) {
        String reason = "Quá thời hạn chuyển khoản, đơn hàng tự động hủy";

        order.setStatus(OrderStatus.CANCELLED);
        order.addStatusHistory(
                OrderStatusHistory.builder()
                        .status(OrderStatus.CANCELLED)
                        .note(reason)
                        .changedAt(LocalDateTime.now())
                        .build()
        );

        // Always true: the release is stored in the outbox within this transaction.
        orderSagaEventPublisher.publishStockReleaseRequested(
                order.getId(),
                order.getItems()
        );

        orderRepository.save(order);

        orderSagaLogService.log(
                order,
                SagaLogStage.STOCK_RELEASE_REQUESTED,
                SagaLogLevel.WARN,
                reason + ", đã gửi yêu cầu nhả hàng",
                SagaLogService.ORDER_SERVICE,
                SagaLogService.PRODUCT_SERVICE,
                null,
                null
        );
    }

    private boolean resendStuckOrderEvent(Order order) {
        try {
            switch (order.getStatus()) {
                case PENDING -> orderSagaEventPublisher.enqueueStockReserveRequested(
                        order.getId(),
                        order.getItems()
                );

                case AWAITING_PAYMENT -> orderSagaEventPublisher.publishPaymentCreateRequested(
                        order.getId(),
                        order.getUserId(),
                        order.getOrderCode(),
                        order.getTotalAmount(),
                        order.getPaymentMethod()
                );

                default -> {
                    log.warn(
                            "SagaReconciliationJob: bỏ qua đơn hàng {} ở trạng thái không mong đợi {}",
                            order.getId(),
                            order.getStatus()
                    );
                    return false;
                }
            }

            return true;
        } catch (Exception exception) {
            log.error(
                    "SagaReconciliationJob: gửi lại sự kiện saga cho đơn hàng {} thất bại: {}",
                    order.getId(),
                    exception.getMessage(),
                    exception
            );

            return false;
        }
    }

    private void reconcileUnconfirmedStockReleases(int stuckThresholdMinutes, int maxAttempts) {
        List<Order> candidates = orderRepository.findByStockReleasePendingTrue();

        for (Order candidate : candidates) {
            try {
                inOrderTransaction(candidate.getId(), order -> {
                    if (order.isStockReleasePending()) {
                        processPendingStockRelease(order, stuckThresholdMinutes, maxAttempts);
                    }
                });
            } catch (Exception exception) {
                log.error(
                        "SagaReconciliationJob: lỗi khi xử lý nhả hàng cho đơn hàng {}: {}",
                        candidate.getId(),
                        exception.getMessage(),
                        exception
                );
            }
        }
    }

    private void processPendingStockRelease(Order order, int stuckThresholdMinutes, int maxAttempts) {
        if (!isStuck(order, stuckThresholdMinutes)) {
            return;
        }

        if (hasPendingOutboxEvent(order)) {
            return;
        }

        // An already-exhausted order (its release outbox row was given up after markExhausted)
        // skips the attempts gate: the release is re-sent until it goes out, without exhausting
        // the order again.
        if (!order.isReconciliationExhausted()
                && order.getReconciliationAttempts() >= maxAttempts) {
            markExhausted(order, maxAttempts);
            return;
        }

        boolean published = orderSagaEventPublisher.publishStockReleaseRequested(
                order.getId(),
                order.getItems()
        );

        if (published) {
            order.setStockReleasePending(false);
        }

        bumpAttempt(order, published, SagaLogService.PRODUCT_SERVICE);
    }

    // An order whose saga event is still waiting in the outbox (e.g. RabbitMQ is down) is not
    // stuck: OutboxRelay will deliver it. Skip it without resending or counting an attempt, so a
    // long broker outage does not push it into markExhausted (auto-cancel).
    // Refund / restock rows are excluded: they are retried forever, and a long-pending one must
    // not block the order's other reconciliation steps.
    private boolean hasPendingOutboxEvent(Order order) {
        boolean pending = outboxEventRepository.existsByAggregateIdAndStatusAndRoutingKeyNotIn(
                order.getId(),
                OutboxStatus.PENDING,
                OrderSagaRoutingKeys.RETRIED_UNTIL_SENT
        );

        if (pending) {
            log.debug(
                    "SagaReconciliationJob: bỏ qua đơn hàng {} vì còn sự kiện outbox đang chờ gửi",
                    order.getId()
            );
        }

        return pending;
    }

    // Re-loads the order and runs the work in a fresh transaction. A version conflict throws out
    // of execute() (rolled back) and is logged by the caller's per-order catch.
    private void inOrderTransaction(UUID orderId, Consumer<Order> work) {
        new TransactionTemplate(transactionManager).executeWithoutResult(status ->
                orderRepository.findById(orderId).ifPresent(work)
        );
    }

    private boolean isStuck(Order order, int stuckThresholdMinutes) {
        LocalDateTime reference = order.getLastReconciliationAttemptAt() != null
                ? order.getLastReconciliationAttemptAt()
                : order.getUpdatedAt();

        return reference.isBefore(
                LocalDateTime.now().minusMinutes(stuckThresholdMinutes)
        );
    }

    /**
     * An order that has been retried {@code max-attempts} times without escaping its stuck
     * state is marked {@code reconciliationExhausted} AND actively compensated: cancelled (if
     * not already) and its stock release requested, instead of being left to hold reserved
     * stock forever with only a warning log (the original design here deliberately never
     * auto-cancelled — see the class javadoc's now-outdated note — but that leaves a real
     * inventory leak whenever the order actually did get stock reserved before the saga got
     * stuck, e.g. its confirmation reply was lost). This is safe because:
     * <ul>
     *   <li>{@code publishStockReleaseRequested} is idempotent on product-service's side even
     *   when nothing was ever reserved for this order (safe no-op, see
     *   {@code InventoryService.release}'s idempotency note) — always attempting it here never
     *   risks releasing something that shouldn't be.</li>
     *   <li>Cancelling first means any very-late saga reply that still arrives after this point
     *   is handled by {@link com.tttn.orderservice.messaging.OrderSagaEventListener}'s existing
     *   "current status" guard (NFR2) — e.g. a late {@code stock.reserved} for an already-
     *   {@code CANCELLED} order re-triggers release instead of wrongly advancing the order.</li>
     * </ul>
     */
    private void markExhausted(Order order, int maxAttempts) {
        order.setReconciliationExhausted(true);

        boolean alreadyCancelled = order.getStatus() == OrderStatus.CANCELLED;

        if (!alreadyCancelled) {
            order.setStatus(OrderStatus.CANCELLED);

            order.addStatusHistory(
                    OrderStatusHistory.builder()
                            .status(OrderStatus.CANCELLED)
                            .note("Hệ thống tự hủy do vượt quá số lần thử xử lý saga tự động")
                            .changedAt(LocalDateTime.now())
                            .build()
            );
        }

        order.setStockReleasePending(true);

        boolean released = orderSagaEventPublisher.publishStockReleaseRequested(
                order.getId(),
                order.getItems()
        );

        if (released) {
            order.setStockReleasePending(false);
        }

        orderRepository.save(order);

        log.warn(
                "SagaReconciliationJob: đơn hàng {} ({}) đã hết {} lần thử reconciliation — "
                        + "đã tự hủy đơn và {} yêu cầu nhả hàng, cần người vận hành kiểm tra lại",
                order.getId(),
                order.getOrderCode(),
                maxAttempts,
                released ? "gửi thành công" : "gửi thất bại (sẽ được thử lại)"
        );

        orderSagaLogService.log(
                order,
                SagaLogStage.RECONCILIATION_EXHAUSTED,
                SagaLogLevel.WARN,
                "Đã hết " + maxAttempts
                        + " lần thử tự động, hệ thống đã tự hủy đơn và yêu cầu nhả hàng",
                SagaLogService.ORDER_SERVICE,
                null,
                "Đã hết " + maxAttempts + " lần thử tự động",
                order.getReconciliationAttempts()
        );

        orderSagaLogService.log(
                order,
                SagaLogStage.STOCK_RELEASE_REQUESTED,
                released ? SagaLogLevel.INFO : SagaLogLevel.WARN,
                released
                        ? "Đã gửi yêu cầu nhả hàng thành công"
                        : "Gửi yêu cầu nhả hàng thất bại, sẽ được thử lại tự động",
                SagaLogService.ORDER_SERVICE,
                SagaLogService.PRODUCT_SERVICE,
                released ? null : "Gửi yêu cầu nhả hàng thất bại",
                null
        );
    }

    private void bumpAttempt(Order order, boolean resent, SagaLogService targetService) {
        order.setReconciliationAttempts(order.getReconciliationAttempts() + 1);
        order.setLastReconciliationAttemptAt(LocalDateTime.now());
        orderRepository.save(order);

        if (resent) {
            log.info(
                    "SagaReconciliationJob: đã gửi lại sự kiện saga cho đơn hàng {} (lần thử {})",
                    order.getId(),
                    order.getReconciliationAttempts()
            );

            orderSagaLogService.log(
                    order,
                    SagaLogStage.RECONCILIATION_RESENT,
                    SagaLogLevel.INFO,
                    "Đã gửi lại lệnh saga (lần thử "
                            + order.getReconciliationAttempts() + ")",
                    SagaLogService.ORDER_SERVICE,
                    targetService,
                    null,
                    order.getReconciliationAttempts()
            );
        }
    }
}
