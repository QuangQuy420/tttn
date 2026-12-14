package com.tttn.userservice.controller;

import com.tttn.userservice.dto.request.RegisterRequest;
import com.tttn.userservice.dto.response.ApiResponse;
import com.tttn.userservice.dto.response.UserResponse;
import com.tttn.userservice.service.AuthService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import com.tttn.userservice.dto.request.LoginRequest;
import com.tttn.userservice.dto.response.AuthResponse;
import com.tttn.userservice.dto.request.ForgotPasswordRequest;
import com.tttn.userservice.dto.request.ResetPasswordRequest;

@RestController
@RequestMapping("/api/v1/auth")
@RequiredArgsConstructor
public class AuthController {

    private final AuthService authService;

    /**
     * {@code POST /api/v1/auth/register} — creates a new account and returns it (201).
     * Access: public. Email and username must be unique (409 otherwise).
     * Writes a {@code users} row with the {@code CUSTOMER} role ({@code user_roles}) and a
     * {@code profiles} row with the full name and phone.
     */
    @PostMapping("/register")
    public ResponseEntity<ApiResponse<UserResponse>> register(
            @Valid @RequestBody RegisterRequest request
    ) {
        UserResponse userResponse = authService.register(request);

        return ResponseEntity
                .status(HttpStatus.CREATED)
                .body(ApiResponse.success(
                        "Đăng ký tài khoản thành công",
                        userResponse
                ));
    }
    /**
     * {@code POST /api/v1/auth/login} — checks the password and returns a signed JWT access token.
     * Access: public. The identifier can be the email or the username.
     * Only {@code ACTIVE} users can log in; any failure returns the same invalid-credentials error.
     */
    @PostMapping("/login")
    public ResponseEntity<ApiResponse<AuthResponse>> login(
            @Valid @RequestBody LoginRequest request
    ) {
        AuthResponse authResponse = authService.login(request);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Đăng nhập thành công",
                        authResponse
                )
        );
    }
    /**
     * {@code POST /api/v1/auth/forgot-password} — creates a password reset token (valid 15 min).
     * Access: public. Always returns success, even when the email is unknown.
     * For a known email, replaces the user's row in {@code password_reset_tokens} (hash only).
     * It does NOT send an email: the raw token is only written to the DEBUG log.
     */
    @PostMapping("/forgot-password")
    public ResponseEntity<ApiResponse<Void>> forgotPassword(
            @Valid @RequestBody ForgotPasswordRequest request
    ) {
        authService.forgotPassword(request);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Nếu email tồn tại, hướng dẫn đặt lại mật khẩu đã được tạo",
                        null
                )
        );
    }

    /**
     * {@code POST /api/v1/auth/reset-password} — sets a new password using a reset token.
     * Access: public. The token works once; it is marked used in {@code password_reset_tokens}.
     * Writes the new password hash to {@code users}. Side effect: sets
     * {@code users.tokens_valid_after}, so all old JWTs of this user stop working.
     */
    @PostMapping("/reset-password")
    public ResponseEntity<ApiResponse<Void>> resetPassword(
            @Valid @RequestBody ResetPasswordRequest request
    ) {
        authService.resetPassword(request);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Đặt lại mật khẩu thành công",
                        null
                )
        );
    }
}