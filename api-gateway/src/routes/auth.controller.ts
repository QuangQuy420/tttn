import {
    Body,
    Controller,
    HttpCode,
    HttpStatus,
    Post,
} from '@nestjs/common';
import { RateLimitTier } from '../auth/rate-limit';
import { AuthProxyService } from '../services/auth-proxy.service';

@Controller('api/auth')
export class AuthController {
    constructor(
        private readonly authProxyService: AuthProxyService,
    ) {}

    /**
     * `POST /api/auth/register` — creates a new user account.
     * Access: public, on the `auth` rate-limit tier. Calls: user-service.
     */
    @Post('register')
    @RateLimitTier('auth')
    register(
        @Body() body: Record<string, unknown>,
    ): Promise<unknown> {
        return this.authProxyService.register(body);
    }

    /**
     * `POST /api/auth/login` — signs a user in. Returns 200, not 201.
     * Access: public, on the `auth` rate-limit tier. Calls: user-service.
     */
    @Post('login')
    @HttpCode(HttpStatus.OK)
    @RateLimitTier('auth')
    login(
        @Body() body: Record<string, unknown>,
    ): Promise<unknown> {
        return this.authProxyService.login(body);
    }

    /**
     * `POST /api/auth/forgot-password` — starts a password reset for an account.
     * Access: public, on the `auth` rate-limit tier. Calls: user-service.
     */
    @Post('forgot-password')
    @HttpCode(HttpStatus.OK)
    @RateLimitTier('auth')
    forgotPassword(
        @Body() body: Record<string, unknown>,
    ): Promise<unknown> {
        return this.authProxyService.forgotPassword(body);
    }

    /**
     * `POST /api/auth/reset-password` — sets a new password with a reset token.
     * Access: public, on the `auth` rate-limit tier. Calls: user-service.
     */
    @Post('reset-password')
    @HttpCode(HttpStatus.OK)
    @RateLimitTier('auth')
    resetPassword(
        @Body() body: Record<string, unknown>,
    ): Promise<unknown> {
        return this.authProxyService.resetPassword(body);
    }
}