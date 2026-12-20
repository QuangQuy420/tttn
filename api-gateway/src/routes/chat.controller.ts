import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  Post,
  Query,
  Req,
  UseGuards,
  UsePipes,
  ValidationPipe,
} from '@nestjs/common';
import { Request } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { RequirePermission } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { RateLimitTier } from '../auth/rate-limit';
import { ChatProxyService } from '../services/chat-proxy.service';
import { AnalyticsRangeQueryDto } from './dto/admin-analytics-query.dto';
import { ChatUsageUsersQueryDto } from './dto/chat-usage-users-query.dto';
import { SendChatMessageDto } from './dto/send-chat-message.dto';

const validationPipe = new ValidationPipe({
  whitelist: true,
  forbidNonWhitelisted: true,
});

/**
 * AI glasses assistant. Thin controller: delegates to `ChatProxyService`.
 * The user id always comes from the JWT; a `userId` in the body is a 400.
 */
@Controller('api/chat')
export class ChatController {
  constructor(private readonly chatProxyService: ChatProxyService) {}

  /**
   * `POST /api/chat/messages` — asks the assistant one question.
   * Access: signed-in (`JwtGuard`), rate-limit tier `chat`.
   * Calls: chat-service with `X-Internal-Key` and `X-User-Id`.
   */
  @Post('messages')
  @HttpCode(200)
  @UseGuards(JwtGuard)
  @RateLimitTier('chat')
  @UsePipes(validationPipe)
  sendMessage(
    @Body() body: SendChatMessageDto,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.chatProxyService.sendMessage(body, request.user.userId);
  }

  /**
   * `GET /api/chat/conversations/latest` — returns the caller's last conversation.
   * Access: signed-in (`JwtGuard`).
   * Calls: chat-service with `X-Internal-Key` and `X-User-Id`.
   */
  @Get('conversations/latest')
  @UseGuards(JwtGuard)
  getLatestConversation(
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.chatProxyService.getLatestConversation(request.user.userId);
  }

  /**
   * `DELETE /api/chat/conversations` — erases the caller's chat text and remembered preferences.
   * Access: signed-in (`JwtGuard`).
   * Calls: chat-service with `X-Internal-Key` and `X-User-Id`.
   */
  @Delete('conversations')
  @UseGuards(JwtGuard)
  eraseConversations(
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.chatProxyService.eraseConversations(request.user.userId);
  }
}

/** Token statistics of the assistant, same `order:manage` convention as `AdminAiController`. */
@Controller('api/admin/chat')
export class AdminChatController {
  constructor(private readonly chatProxyService: ChatProxyService) {}

  /**
   * `GET /api/admin/chat/usage` — returns questions and Gemini tokens per day.
   * Access: permission `order:manage`.
   * Calls: chat-service with `X-Internal-Key`. Query: `from`, `to`.
   */
  @Get('usage')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(validationPipe)
  getUsage(@Query() query: AnalyticsRangeQueryDto): Promise<unknown> {
    return this.chatProxyService.getUsage({ ...query });
  }

  /**
   * `GET /api/admin/chat/usage/users` — returns who asked on one day, most questions first.
   * Access: permission `order:manage`.
   * Calls: chat-service with `X-Internal-Key`. Query: `date`. User ids and counts only.
   */
  @Get('usage/users')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(validationPipe)
  getUsageByUser(@Query() query: ChatUsageUsersQueryDto): Promise<unknown> {
    return this.chatProxyService.getUsageByUser(query.date);
  }
}
