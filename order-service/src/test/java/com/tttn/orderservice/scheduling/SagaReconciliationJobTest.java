package com.tttn.orderservice.scheduling;

import com.tttn.orderservice.dto.response.ReconciliationSettingsResponse;
import com.tttn.orderservice.entity.Order;
import com.tttn.orderservice.enums.OrderStatus;
import com.tttn.orderservice.enums.OutboxStatus;
import com.tttn.orderservice.messaging.OrderSagaEventPublisher;
import com.tttn.orderservice.messaging.OrderSagaRoutingKeys;
import com.tttn.orderservice.repository.OrderRepository;
import com.tttn.orderservice.repository.OutboxEventRepository;
import com.tttn.orderservice.service.OrderSagaLogService;
import com.tttn.orderservice.service.ReconciliationSettingsService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.time.LocalDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
@DisplayName("SagaReconciliationJob - bỏ qua đơn còn sự kiện outbox PENDING")
class SagaReconciliationJobTest {

    private static final int MAX_ATTEMPTS = 3;

    @Mock
    private OrderRepository orderRepository;

    @Mock
    private OrderSagaEventPublisher orderSagaEventPublisher;

    @Mock
    private OrderSagaLogService orderSagaLogService;

    @Mock
    private ReconciliationSettingsService reconciliationSettingsService;

    @Mock
    private OutboxEventRepository outboxEventRepository;

    private SagaReconciliationJob job;

    @BeforeEach
    void setUp() {
        job = new SagaReconciliationJob(
                orderRepository,
                orderSagaEventPublisher,
                orderSagaLogService,
                reconciliationSettingsService,
                outboxEventRepository,
                mock(org.springframework.transaction.PlatformTransactionManager.class)
        );

        when(reconciliationSettingsService.get()).thenReturn(
                new ReconciliationSettingsResponse(60000, 1, MAX_ATTEMPTS, null, null)
        );
    }

    @Test
    @DisplayName("Đơn kẹt nhưng còn outbox PENDING (broker chết) → không gửi lại, không tăng lần thử, không tự huỷ")
    void reconcile_WhenOrderHasPendingOutboxEvent_ShouldSkipIt() {
        // Already at max attempts: without the outbox check this order would be auto-cancelled.
        Order order = stuckPendingOrder(MAX_ATTEMPTS);

        when(orderRepository.findByStatusInAndReconciliationExhaustedFalse(anyList()))
                .thenReturn(List.of(order));
        when(orderRepository.findById(order.getId())).thenReturn(Optional.of(order));
        when(outboxEventRepository.existsByAggregateIdAndStatusAndRoutingKeyNotIn(
                order.getId(),
                OutboxStatus.PENDING,
                OrderSagaRoutingKeys.RETRIED_UNTIL_SENT
        ))
                .thenReturn(true);

        job.reconcile();

        assertEquals(OrderStatus.PENDING, order.getStatus());
        assertFalse(order.isReconciliationExhausted());
        assertEquals(MAX_ATTEMPTS, order.getReconciliationAttempts());

        verifyNoInteractions(orderSagaEventPublisher, orderSagaLogService);
        verify(orderRepository, never()).save(any(Order.class));
    }

    @Test
    @DisplayName("Đơn kẹt và không còn outbox PENDING → vẫn gửi lại như cũ")
    void reconcile_WhenOrderHasNoPendingOutboxEvent_ShouldResend() {
        Order order = stuckPendingOrder(0);

        when(orderRepository.findByStatusInAndReconciliationExhaustedFalse(anyList()))
                .thenReturn(List.of(order));
        when(orderRepository.findById(order.getId())).thenReturn(Optional.of(order));
        when(outboxEventRepository.existsByAggregateIdAndStatusAndRoutingKeyNotIn(
                order.getId(),
                OutboxStatus.PENDING,
                OrderSagaRoutingKeys.RETRIED_UNTIL_SENT
        ))
                .thenReturn(false);

        job.reconcile();

        verify(orderSagaEventPublisher)
                .enqueueStockReserveRequested(order.getId(), order.getItems());
        assertEquals(1, order.getReconciliationAttempts());
    }

    @Test
    @DisplayName("Đơn chuyển khoản còn hạn → chỉ nhắc lại yêu cầu thanh toán, không tính lần thử, không huỷ")
    void reconcile_WhenTransferStillInTime_ShouldKeepWaiting() {
        Order order = transferOrder(LocalDateTime.now().plusMinutes(5));

        job.reconcile();

        assertEquals(OrderStatus.AWAITING_PAYMENT, order.getStatus());
        assertEquals(MAX_ATTEMPTS, order.getReconciliationAttempts());
        verify(orderSagaEventPublisher).publishPaymentCreateRequested(
                order.getId(), null, order.getOrderCode(), null, "SEPAY");
        verify(orderSagaEventPublisher, never()).publishStockReleaseRequested(any(), any());
    }

    @Test
    @DisplayName("Đơn chuyển khoản vừa hết hạn → vẫn chờ thêm thời gian ngân hàng báo tiền")
    void reconcile_WhenTransferJustExpired_ShouldWaitForGrace() {
        Order order = transferOrder(LocalDateTime.now().minusMinutes(1));

        job.reconcile();

        assertEquals(OrderStatus.AWAITING_PAYMENT, order.getStatus());
    }

    @Test
    @DisplayName("Đơn chuyển khoản quá hạn → huỷ và nhả hàng")
    void reconcile_WhenTransferExpired_ShouldCancelAndRelease() {
        Order order = transferOrder(LocalDateTime.now().minusMinutes(3));

        job.reconcile();

        assertEquals(OrderStatus.CANCELLED, order.getStatus());
        verify(orderSagaEventPublisher)
                .publishStockReleaseRequested(order.getId(), order.getItems());
        verify(orderSagaEventPublisher, never())
                .publishPaymentCreateRequested(any(), any(), any(), any(), any());
    }

    private Order transferOrder(LocalDateTime paymentDeadline) {
        Order order = Order.builder()
                .id(UUID.randomUUID())
                .orderCode("ORD-20261222-001")
                .status(OrderStatus.AWAITING_PAYMENT)
                .paymentMethod("SEPAY")
                .paymentDeadline(paymentDeadline)
                .updatedAt(LocalDateTime.now().minusMinutes(30))
                // Already at the limit: a normal order would be auto-cancelled.
                .reconciliationAttempts(MAX_ATTEMPTS)
                .build();
        when(orderRepository.findByStatusInAndReconciliationExhaustedFalse(anyList()))
                .thenReturn(List.of(order));
        when(orderRepository.findById(order.getId())).thenReturn(Optional.of(order));
        return order;
    }

    private Order stuckPendingOrder(int reconciliationAttempts) {
        return Order.builder()
                .id(UUID.randomUUID())
                .orderCode("ORD-20260929-001")
                .status(OrderStatus.PENDING)
                .updatedAt(LocalDateTime.now().minusMinutes(30))
                .reconciliationAttempts(reconciliationAttempts)
                .build();
    }
}
