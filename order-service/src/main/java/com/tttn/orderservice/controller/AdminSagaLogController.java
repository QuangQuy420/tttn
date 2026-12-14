package com.tttn.orderservice.controller;

import com.tttn.orderservice.dto.response.ApiResponse;
import com.tttn.orderservice.dto.response.OrderLogSummaryResponse;
import com.tttn.orderservice.dto.response.OrderSagaLogResponse;
import com.tttn.orderservice.dto.response.SagaLogDayResponse;
import com.tttn.orderservice.service.OrderSagaLogService;
import lombok.RequiredArgsConstructor;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

/**
 * Admin-only read API over the checkout saga's audit trail (FR16) — same "no in-service
 * permission guard" convention as {@link OrderController}'s other {@code /admin/...} routes:
 * permission checking (`order:manage`) happens at api-gateway's {@code PermissionsGuard}, this
 * service trusts the gateway.
 */
@RestController
@RequestMapping("/api/v1/admin/saga-logs")
@RequiredArgsConstructor
public class AdminSagaLogController {

    private final OrderSagaLogService orderSagaLogService;

    /**
     * {@code GET /api/v1/admin/saga-logs/days} — lists the days that have saga logs, paged.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code order_saga_logs};
     * each day has its log count and a flag for any WARN entry.
     */
    @GetMapping("/days")
    public ResponseEntity<ApiResponse<List<SagaLogDayResponse>>> getLogDays(
            @RequestParam(defaultValue = "1")
            int page,
            @RequestParam(defaultValue = "20")
            int limit
    ) {
        return ResponseEntity.ok(
                ApiResponse.page(orderSagaLogService.getLogDays(page, limit))
        );
    }

    /**
     * {@code GET /api/v1/admin/saga-logs/days/{date}} — one summary per order logged that day.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code order_saga_logs};
     * paged, the most recently active order first. 400 for a bad date.
     */
    @GetMapping("/days/{date}")
    public ResponseEntity<ApiResponse<List<OrderLogSummaryResponse>>> getOrdersForDay(
            // A malformed date fails conversion → MethodArgumentTypeMismatchException → 400.
            @PathVariable @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate date,
            @RequestParam(defaultValue = "1")
            int page,
            @RequestParam(defaultValue = "20")
            int limit
    ) {
        return ResponseEntity.ok(
                ApiResponse.page(
                        orderSagaLogService.getOrdersForDay(
                                date,
                                page,
                                limit
                        )
                )
        );
    }

    /**
     * {@code GET /api/v1/admin/saga-logs/orders/{orderId}} — all saga log entries of one order.
     * Called by the gateway, which checks {@code order:manage}. Reads {@code order_saga_logs};
     * paged, oldest first.
     */
    @GetMapping("/orders/{orderId}")
    public ResponseEntity<ApiResponse<List<OrderSagaLogResponse>>> getOrderLogs(
            @PathVariable UUID orderId,
            @RequestParam(defaultValue = "1")
            int page,
            @RequestParam(defaultValue = "20")
            int limit
    ) {
        return ResponseEntity.ok(
                ApiResponse.page(
                        orderSagaLogService.getOrderLogs(orderId, page, limit)
                )
        );
    }
}
