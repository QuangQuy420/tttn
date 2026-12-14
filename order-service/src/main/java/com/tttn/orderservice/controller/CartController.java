package com.tttn.orderservice.controller;

import com.tttn.orderservice.dto.request.AddCartItemRequest;
import com.tttn.orderservice.dto.request.UpdateCartItemRequest;
import com.tttn.orderservice.dto.response.ApiResponse;
import com.tttn.orderservice.dto.response.CartRefreshResponse;
import com.tttn.orderservice.dto.response.CartResponse;
import com.tttn.orderservice.service.CartService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/carts")
@RequiredArgsConstructor
public class CartController {

    private final CartService cartService;

    /**
     * {@code GET /api/v1/carts/{userId}} — returns the user's cart.
     * Called by the gateway. Reads the Redis key {@code cart:{userId}}.
     * Returns an empty cart when the key does not exist; nothing is written.
     */
    @GetMapping("/{userId}")
    public ResponseEntity<ApiResponse<CartResponse>> getCart(
            @PathVariable UUID userId
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(cartService.getCart(userId))
        );
    }

    /**
     * {@code POST /api/v1/carts/{userId}/refresh} — updates cart items from current product data.
     * Called by the gateway. Fetches each product from product-service, then rewrites price,
     * snapshot and availability in {@code cart:{userId}} (under {@code cart-lock:}) if changed.
     * Returns the cart plus the variant ids whose price or availability changed.
     */
    @PostMapping("/{userId}/refresh")
    public ResponseEntity<ApiResponse<CartRefreshResponse>> refreshCart(
            @PathVariable UUID userId
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(cartService.refreshCart(userId))
        );
    }

    /**
     * {@code POST /api/v1/carts/{userId}/items} — adds one product variant to the cart.
     * Called by the gateway. Checks the product and stock with product-service, then writes
     * {@code cart:{userId}} (under {@code cart-lock:}); an existing item gets a higher quantity.
     * Side effect: publishes an add-to-cart behavior event to RabbitMQ.
     */
    @PostMapping("/{userId}/items")
    public ResponseEntity<ApiResponse<CartResponse>> addItem(
            @PathVariable UUID userId,
            @Valid @RequestBody AddCartItemRequest request
    ) {
        return ResponseEntity
                .status(HttpStatus.CREATED)
                .body(ApiResponse.ok(cartService.addItem(userId, request)));
    }

    /**
     * {@code PUT /api/v1/carts/{userId}/items/{variantId}} — sets the quantity of one cart item.
     * Called by the gateway. Checks stock with product-service, then rewrites the item in
     * {@code cart:{userId}} (under {@code cart-lock:}). 404 when the cart or item is missing.
     */
    @PutMapping("/{userId}/items/{variantId}")
    public ResponseEntity<ApiResponse<CartResponse>> updateItem(
            @PathVariable UUID userId,
            @PathVariable UUID variantId,
            @Valid @RequestBody UpdateCartItemRequest request
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(
                        cartService.updateItem(
                                userId,
                                variantId,
                                request
                        )
                )
        );
    }

    /**
     * {@code DELETE /api/v1/carts/{userId}/items/{variantId}} — removes one item from the cart.
     * Called by the gateway. Writes {@code cart:{userId}} (under {@code cart-lock:}); deletes the
     * key when the last item is removed. 404 when the cart or item is missing.
     */
    @DeleteMapping("/{userId}/items/{variantId}")
    public ResponseEntity<ApiResponse<CartResponse>> removeItem(
            @PathVariable UUID userId,
            @PathVariable UUID variantId
    ) {
        return ResponseEntity.ok(
                ApiResponse.ok(cartService.removeItem(userId, variantId))
        );
    }

    /**
     * {@code DELETE /api/v1/carts/{userId}} — empties the cart.
     * Called by the gateway. Deletes the Redis key {@code cart:{userId}} (under
     * {@code cart-lock:}). Returns 204.
     */
    @DeleteMapping("/{userId}")
    public ResponseEntity<Void> clearCart(
            @PathVariable UUID userId
    ) {
        cartService.clearCart(userId);

        return ResponseEntity.noContent().build();
    }
}
