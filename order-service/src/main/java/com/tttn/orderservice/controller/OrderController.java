package com.tttn.orderservice.controller;

import com.tttn.orderservice.dto.request.CancelOrderRequest;
import com.tttn.orderservice.dto.request.CheckoutRequest;
import com.tttn.orderservice.dto.request.UpdateOrderStatusRequest;
import com.tttn.orderservice.dto.response.*;
import com.tttn.orderservice.enums.OrderStatus;
import com.tttn.orderservice.service.CheckoutIdempotencyService;
import com.tttn.orderservice.service.OrderService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1")
@RequiredArgsConstructor
public class OrderController {

    private final OrderService orderService;
    private final CheckoutIdempotencyService checkoutIdempotencyService;

    /**
     * {@code POST /api/v1/users/{userId}/checkout} — makes a PENDING order from chosen cart items.
     * Called by the gateway. Checks price and stock with product-service; 409 when they changed.
     * Writes {@code orders}, {@code order_items}, {@code order_saga_logs} and
     * {@code checkout_idempotency_keys}, plus a {@code stock.reserve.requested} outbox row.
     */
    // Optional Idempotency-Key header: a retry with the same key replays the first response
    // (same 201 status) with "Idempotent-Replayed: true" instead of creating a second order.
    @PostMapping("/users/{userId}/checkout")
    public ResponseEntity<ApiResponse<CheckoutResponse>> checkout(
            @PathVariable UUID userId,
            @RequestHeader(value = "Idempotency-Key", required = false)
            String idempotencyKey,
            @Valid @RequestBody CheckoutRequest request
    ) {
        IdempotentCheckoutResult result = checkoutIdempotencyService.checkout(
                userId,
                idempotencyKey,
                request
        );

        ResponseEntity.BodyBuilder builder = ResponseEntity.status(HttpStatus.CREATED);

        if (result.replayed()) {
            builder.header("Idempotent-Replayed", "true");
        }

        return builder.body(ApiResponse.ok(result.response()));
    }

    /**
     * {@code GET /api/v1/users/{userId}/orders} — lists one user's orders, newest first.
     * Called by the gateway. Reads {@code orders}; optional {@code status} filter, paged.
     */
    @GetMapping("/users/{userId}/orders")
    public ResponseEntity<ApiResponse<List<OrderSummaryResponse>>>
    getOrders(
            @PathVariable UUID userId,
            @RequestParam(required = false)
            OrderStatus status,
            @RequestParam(defaultValue = "1")
            int page,
            @RequestParam(defaultValue = "20")
            int limit
    ) {
        return ResponseEntity.ok(
                ApiResponse.page(
                        orderService.getOrders(
                                userId,
                                status,
                                page,
                                limit
                        )
                )
        );
    }

    /**
     * {@code GET /api/v1/users/{userId}/orders/{orderId}} — returns one order of this user.
     * Called by the gateway. Reads {@code orders}; 404 when the order is not this user's.
     */
    @GetMapping("/users/{userId}/orders/{orderId}")
    public ResponseEntity<ApiResponse<OrderResponse>> getOrderDetail(
            @PathVariable UUID userId,
            @PathVariable UUID orderId
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(
                        orderService.getOrderDetail(
                                userId,
                                orderId
                        )
                )
        );
    }

    /**
     * {@code POST /api/v1/users/{userId}/orders/{orderId}/cancel} — the user cancels their order.
     * Called by the gateway. Only PENDING, AWAITING_PAYMENT or CONFIRMED orders; adds a status
     * history row. Side effect: writes {@code outbox_events} and {@code order_saga_logs} rows —
     * a stock release for an unpaid order, or a refund + restock for a CONFIRMED (paid) order.
     */
    @PostMapping("/users/{userId}/orders/{orderId}/cancel")
    public ResponseEntity<ApiResponse<OrderResponse>> cancelOrder(
            @PathVariable UUID userId,
            @PathVariable UUID orderId,
            @Valid @RequestBody CancelOrderRequest request
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(
                        orderService.cancelOrder(
                                userId,
                                orderId,
                                request
                        )
                )
        );
    }

    /**
     * {@code PATCH /api/v1/admin/orders/{orderId}/status} — an admin sets a new order status.
     * Called by the gateway, which checks {@code order:manage}; {@code X-User-Id} is the admin.
     * Only allowed transitions; adds a status history row. CANCELLED follows the user cancel path
     * (stock release, or refund + restock via {@code outbox_events} and {@code order_saga_logs}).
     */
    @PatchMapping("/admin/orders/{orderId}/status")
    public ResponseEntity<ApiResponse<OrderResponse>> updateStatus(
            @PathVariable UUID orderId,
            @RequestHeader("X-User-Id")
            UUID changedBy,
            @Valid @RequestBody
            UpdateOrderStatusRequest request
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(
                        orderService.updateOrderStatus(
                                orderId,
                                changedBy,
                                request
                        )
                )
        );
    }

    /**
     * {@code GET /api/v1/admin/orders} — lists all orders, newest first.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code orders}; optional
     * {@code status} filter, paged.
     */
    @GetMapping("/admin/orders")
    public ResponseEntity<ApiResponse<List<OrderSummaryResponse>>>
    getAllOrders(
            @RequestParam(required = false)
            OrderStatus status,
            @RequestParam(defaultValue = "1")
            int page,
            @RequestParam(defaultValue = "20")
            int limit
    ) {
        return ResponseEntity.ok(
                ApiResponse.page(
                        orderService.getAllOrders(
                                status,
                                page,
                                limit
                        )
                )
        );
    }

    /**
     * {@code GET /api/v1/admin/orders/summary} — the total order count and the count per status.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code orders}.
     */
    @GetMapping("/admin/orders/summary")
    public ResponseEntity<ApiResponse<AdminOrderSummaryResponse>> getOrdersSummary() {
        return ResponseEntity.ok(
                ApiResponse.ok(orderService.getOrdersSummary())
        );
    }

    /**
     * {@code GET /api/v1/admin/orders/{orderId}} — returns any order by id.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code orders}; 404 when
     * missing.
     */
    @GetMapping("/admin/orders/{orderId}")
    public ResponseEntity<ApiResponse<OrderResponse>> getOrderDetailForAdmin(
            @PathVariable UUID orderId
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(orderService.getOrderDetailForAdmin(orderId))
        );
    }
}