package com.tttn.userservice.controller;

import com.tttn.userservice.dto.response.ApiResponse;
import com.tttn.userservice.dto.response.PermissionListResponse;
import com.tttn.userservice.service.PermissionService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

@RestController
@RequestMapping("/internal/v1/users")
@RequiredArgsConstructor
public class InternalAuthorizationController {

    private final PermissionService permissionService;

    /**
     * {@code GET /internal/v1/users/{userId}/permissions} — returns a user's permission codes,
     * status and {@code tokensValidAfter} (epoch seconds, or null).
     * Access: internal ({@code X-Internal-Key}, checked by {@code InternalApiKeyFilter}).
     * Used by the gateway for its permission cache. Reads {@code users}, {@code role_permissions}.
     */
    @GetMapping("/{userId}/permissions")
    public ResponseEntity<ApiResponse<PermissionListResponse>> getPermissions(
            @PathVariable UUID userId
    ) {
        PermissionListResponse response = permissionService.getAuthorizationState(userId);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Lấy danh sách quyền của người dùng thành công",
                        response
                )
        );
    }
}
