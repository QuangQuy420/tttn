package com.tttn.userservice.controller;

import com.tttn.userservice.dto.request.RoleCreateRequest;
import com.tttn.userservice.dto.request.RoleUpdateRequest;
import com.tttn.userservice.dto.response.ApiResponse;
import com.tttn.userservice.dto.response.PermissionResponse;
import com.tttn.userservice.dto.response.RoleResponse;
import com.tttn.userservice.exception.BusinessException;
import com.tttn.userservice.exception.ErrorCode;
import com.tttn.userservice.service.PermissionService;
import com.tttn.userservice.service.RoleService;
import com.tttn.userservice.util.AuthTokenResolver;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
public class RoleController {

    private static final String MANAGE_ROLES_PERMISSION = "role:manage";

    private final RoleService roleService;
    private final PermissionService permissionService;
    private final AuthTokenResolver authTokenResolver;

    /**
     * {@code GET /api/v1/roles} — lists roles with their permissions, sorted by name, one page.
     * Access: {@code Authorization} JWT and permission {@code role:manage}, checked here.
     * Reads {@code roles} and {@code role_permissions}.
     */
    @GetMapping("/api/v1/roles")
    public ResponseEntity<ApiResponse<List<RoleResponse>>> listRoles(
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
                        "Lấy danh sách vai trò thành công",
                        roleService.listRoles(page, limit)
                )
        );
    }

    /**
     * {@code POST /api/v1/roles} — creates a role with a set of permissions (201).
     * Access: {@code Authorization} JWT and permission {@code role:manage}, checked here.
     * Writes {@code roles} and {@code role_permissions}. 409 when the name is taken; every
     * permission id must exist.
     */
    @PostMapping("/api/v1/roles")
    public ResponseEntity<ApiResponse<RoleResponse>> createRole(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @Valid @RequestBody RoleCreateRequest request
    ) {
        requirePermission(authorizationHeader);

        return ResponseEntity
                .status(HttpStatus.CREATED)
                .body(ApiResponse.success(
                        "Tạo vai trò thành công",
                        roleService.createRole(request)
                ));
    }

    /**
     * {@code PUT /api/v1/roles/{roleId}} — replaces a role's name, description and permissions.
     * Access: {@code Authorization} JWT and permission {@code role:manage}, checked here.
     * Writes {@code roles} and {@code role_permissions}. {@code ADMIN} and {@code CUSTOMER} cannot
     * be renamed, and {@code ADMIN} must keep {@code role:manage} and {@code user:manage-roles}.
     */
    @PutMapping("/api/v1/roles/{roleId}")
    public ResponseEntity<ApiResponse<RoleResponse>> updateRole(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @PathVariable UUID roleId,
            @Valid @RequestBody RoleUpdateRequest request
    ) {
        requirePermission(authorizationHeader);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Cập nhật vai trò thành công",
                        roleService.updateRole(roleId, request)
                )
        );
    }

    /**
     * {@code DELETE /api/v1/roles/{roleId}} — deletes a role.
     * Access: {@code Authorization} JWT and permission {@code role:manage}, checked here.
     * Writes {@code roles}. {@code ADMIN} and {@code CUSTOMER} cannot be deleted, and a role
     * that any user still holds ({@code user_roles}) cannot be deleted.
     */
    @DeleteMapping("/api/v1/roles/{roleId}")
    public ResponseEntity<ApiResponse<Void>> deleteRole(
            @RequestHeader(
                    value = "Authorization",
                    required = false
            ) String authorizationHeader,
            @PathVariable UUID roleId
    ) {
        requirePermission(authorizationHeader);

        roleService.deleteRole(roleId);

        return ResponseEntity.ok(
                ApiResponse.success(
                        "Xóa vai trò thành công",
                        null
                )
        );
    }

    /**
     * {@code GET /api/v1/permissions} — lists all permissions, sorted by code, one page at a time.
     * Access: {@code Authorization} JWT and permission {@code role:manage}, checked here.
     * Reads {@code permissions}.
     */
    @GetMapping("/api/v1/permissions")
    public ResponseEntity<ApiResponse<List<PermissionResponse>>> listPermissions(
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
                        "Lấy danh sách quyền thành công",
                        roleService.listPermissions(page, limit)
                )
        );
    }

    private void requirePermission(String authorizationHeader) {
        UUID callingUserId = authTokenResolver.resolveUserId(authorizationHeader);

        if (!permissionService.hasPermission(callingUserId, MANAGE_ROLES_PERMISSION)) {
            throw new BusinessException(ErrorCode.FORBIDDEN);
        }
    }
}
