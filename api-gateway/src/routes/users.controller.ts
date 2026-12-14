import {
    Body,
    Controller,
    Delete,
    Get,
    Headers,
    HttpCode,
    HttpStatus,
    Param,
    Post,
    Put,
    Query,
    Req,
    UseGuards,
} from '@nestjs/common';
import { Request } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { RequirePermission } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { UuidPipe } from '../common/uuid.pipe';
import { PermissionsCacheService } from '../services/permissions-cache.service';
import { UsersProxyService } from '../services/users-proxy.service';

@Controller('api/users')
export class UsersController {
    constructor(
        private readonly usersProxyService: UsersProxyService,
        private readonly permissionsCacheService: PermissionsCacheService,
    ) {}

    /**
     * `GET /api/users` — lists users; the query string is passed on.
     * Access: permission `user:manage-roles`. Calls: user-service.
     */
    @Get()
    @UseGuards(JwtGuard, PermissionsGuard)
    @RequirePermission('user:manage-roles')
    listUsers(
        @Query() query: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.listUsers(query, authorization);
    }

    /**
     * `GET /api/users/me` — returns the signed-in user's profile.
     * Access: signed-in (`JwtGuard`). Calls: user-service with the caller's token.
     */
    @Get('me')
    @UseGuards(JwtGuard)
    getProfile(
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.getProfile(authorization);
    }

    /**
     * `PUT /api/users/me` — updates the signed-in user's profile.
     * Access: signed-in (`JwtGuard`). Calls: user-service with the caller's token.
     */
    @Put('me')
    @UseGuards(JwtGuard)
    updateProfile(
        @Body() body: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.updateProfile(
            body,
            authorization,
        );
    }

    /**
     * `PUT /api/users/change-password` — changes the signed-in user's password.
     * Access: signed-in (`JwtGuard`). Calls: user-service.
     * Side effect: after success, clears the caller's `perm:{userId}` cache entry,
     * so the old token is rejected at once.
     */
    @Put('change-password')
    @UseGuards(JwtGuard)
    async changePassword(
        @Body() body: Record<string, unknown>,
        @Req() request: Request & { user: AuthenticatedUser },
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        const result = await this.usersProxyService.changePassword(
            body,
            authorization,
        );
        // user-service moved `tokensValidAfter`: drop the cached auth state so
        // the old token is rejected at once, not after the 60 s TTL.
        await this.permissionsCacheService.invalidateUser(request.user.userId);
        return result;
    }

    /**
     * `GET /api/users/me/addresses` — lists the signed-in user's addresses.
     * Access: signed-in (`JwtGuard`). Calls: user-service (`/api/v1/addresses`).
     */
    @Get('me/addresses')
    @UseGuards(JwtGuard)
    listAddresses(
        @Query() query: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.listAddresses(query, authorization);
    }

    /**
     * `POST /api/users/me/addresses` — adds an address for the signed-in user.
     * Access: signed-in (`JwtGuard`). Calls: user-service. Returns 200, not 201.
     */
    @Post('me/addresses')
    @UseGuards(JwtGuard)
    @HttpCode(HttpStatus.OK)
    createAddress(
        @Body() body: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.createAddress(body, authorization);
    }

    /**
     * `PUT /api/users/me/addresses/:id` — updates one of the caller's addresses.
     * Access: signed-in (`JwtGuard`). Calls: user-service with the caller's token.
     */
    @Put('me/addresses/:id')
    @UseGuards(JwtGuard)
    updateAddress(
        @Param('id', UuidPipe) id: string,
        @Body() body: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.updateAddress(id, body, authorization);
    }

    /**
     * `DELETE /api/users/me/addresses/:id` — deletes one of the caller's addresses.
     * Access: signed-in (`JwtGuard`). Calls: user-service with the caller's token.
     */
    @Delete('me/addresses/:id')
    @UseGuards(JwtGuard)
    deleteAddress(
        @Param('id', UuidPipe) id: string,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        return this.usersProxyService.deleteAddress(id, authorization);
    }

    /**
     * `POST /api/users/:id/roles` — gives a role to a user.
     * Access: permission `user:manage-roles`. Calls: user-service.
     * Side effect: after success, clears that user's `perm:{id}` cache entry.
     */
    @Post(':id/roles')
    @UseGuards(JwtGuard, PermissionsGuard)
    @RequirePermission('user:manage-roles')
    async assignRole(
        @Param('id', UuidPipe) id: string,
        @Body() body: Record<string, unknown>,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        const result = await this.usersProxyService.assignRoleToUser(
            id,
            body,
            authorization,
        );
        // Only after user-service accepted the change (an upstream error skips this).
        await this.permissionsCacheService.invalidateUser(id);
        return result;
    }

    /**
     * `DELETE /api/users/:id/roles/:roleId` — takes a role away from a user.
     * Access: permission `user:manage-roles`. Calls: user-service.
     * Side effect: after success, clears that user's `perm:{id}` cache entry.
     */
    @Delete(':id/roles/:roleId')
    @UseGuards(JwtGuard, PermissionsGuard)
    @RequirePermission('user:manage-roles')
    async removeRole(
        @Param('id', UuidPipe) id: string,
        @Param('roleId', UuidPipe) roleId: string,
        @Headers('authorization') authorization?: string,
    ): Promise<unknown> {
        const result = await this.usersProxyService.removeRoleFromUser(
            id,
            roleId,
            authorization,
        );
        await this.permissionsCacheService.invalidateUser(id);
        return result;
    }
}