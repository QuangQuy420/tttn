package com.tttn.userservice.controller;

import com.tttn.userservice.dto.request.ChangePasswordRequest;
import com.tttn.userservice.dto.request.UpdateProfileRequest;
import com.tttn.userservice.dto.response.ApiResponse;
import com.tttn.userservice.dto.response.ProfileResponse;
import com.tttn.userservice.dto.response.UserResponse;
import com.tttn.userservice.exception.BusinessException;
import com.tttn.userservice.exception.ErrorCode;
import com.tttn.userservice.service.PermissionService;
import com.tttn.userservice.service.UserService;
import com.tttn.userservice.util.AuthTokenResolver;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/users")
@RequiredArgsConstructor
public class UserController {

    private static final String MANAGE_USER_ROLES_PERMISSION = "user:manage-roles";

    private final UserService userService;
    private final PermissionService permissionService;
    private final AuthTokenResolver authTokenResolver;

    /**
     * {@code GET /api/v1/users} — lists all users with their role names, newest first, one page.
     * Access: {@code Authorization} JWT with permission {@code user:manage-roles}, checked in
     * this service. Reads {@code users} and {@code user_roles}.
     */
    @GetMapping
    public ResponseEntity<ApiResponse<List<UserResponse>>> listUsers(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @RequestParam(value = "page", defaultValue = "1") int page,
            @RequestParam(value = "limit", defaultValue = "20") int limit
    ) {
        requirePermission(authorizationHeader);

        return ResponseEntity.ok(
                ApiResponse.page(
                        "Lấy danh sách người dùng thành công",
                        userService.listUsers(page, limit)
                )
        );
    }

    /**
     * {@code GET /api/v1/users/me} — returns the caller's account, profile, roles and permissions.
     * Access: {@code Authorization} JWT; the user id comes from the token.
     * Reads {@code users}, {@code profiles} and the caller's roles and their permissions.
     */
    @GetMapping("/me")
    public ResponseEntity<ApiResponse<ProfileResponse>> getProfile(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader
    ) {
        UUID userId = authTokenResolver.resolveUserId(authorizationHeader);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Lấy thông tin cá nhân thành công",
                        userService.getProfile(userId)
                )
        );
    }

    /**
     * {@code PUT /api/v1/users/me} — updates the caller's profile.
     * Access: {@code Authorization} JWT; the user id comes from the token. Writes {@code profiles}.
     * Only fields sent in the body change; a blank phone, avatar URL or address clears it.
     */
    @PutMapping("/me")
    public ResponseEntity<ApiResponse<ProfileResponse>> updateProfile(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @Valid @RequestBody UpdateProfileRequest request
    ) {
        UUID userId = authTokenResolver.resolveUserId(authorizationHeader);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Cập nhật thông tin cá nhân thành công",
                        userService.updateProfile(userId, request)
                )
        );
    }

    /**
     * {@code PUT /api/v1/users/change-password} — changes the caller's password.
     * Access: {@code Authorization} JWT. The current password must match; the new one must differ.
     * Writes the new password hash to {@code users}. Side effect: sets
     * {@code users.tokens_valid_after}, so all old JWTs stop working, even the caller's own.
     */
    @PutMapping("/change-password")
    public ResponseEntity<ApiResponse<Void>> changePassword(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @Valid @RequestBody ChangePasswordRequest request
    ) {
        UUID userId = authTokenResolver.resolveUserId(authorizationHeader);

        userService.changePassword(userId, request);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Đổi mật khẩu thành công",
                        null
                )
        );
    }

    private void requirePermission(String authorizationHeader) {
        UUID callingUserId = authTokenResolver.resolveUserId(authorizationHeader);

        if (!permissionService.hasPermission(callingUserId, MANAGE_USER_ROLES_PERMISSION)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
    }
}