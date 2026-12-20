import { ValidationPipe } from '@nestjs/common';
import { GUARDS_METADATA } from '@nestjs/common/constants';
import { Request } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { PERMISSIONS_KEY } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { RATE_LIMIT_TIER } from '../auth/rate-limit';
import { ChatProxyService } from '../services/chat-proxy.service';
import { AdminChatController, ChatController } from './chat.controller';
import { SendChatMessageDto } from './dto/send-chat-message.dto';

describe('ChatController', () => {
  const proxy = { sendMessage: jest.fn(), getLatestConversation: jest.fn(), eraseConversations: jest.fn() };
  const controller = new ChatController(proxy as unknown as ChatProxyService);
  const request = { user: { userId: 'user-1' } } as unknown as Request & {
    user: AuthenticatedUser;
  };

  it('requires a JWT and the chat rate limit', () => {
    const { sendMessage, getLatestConversation, eraseConversations } = ChatController.prototype;
    expect(Reflect.getMetadata(GUARDS_METADATA, eraseConversations)).toEqual([JwtGuard]);
    expect(Reflect.getMetadata(GUARDS_METADATA, sendMessage)).toEqual([JwtGuard]);
    expect(Reflect.getMetadata(GUARDS_METADATA, getLatestConversation)).toEqual([JwtGuard]);
    expect(Reflect.getMetadata(RATE_LIMIT_TIER, sendMessage)).toBe('chat');
  });

  it('takes the user id from the JWT', async () => {
    await controller.sendMessage({ message: 'Kính tròn?' }, request);
    expect(proxy.sendMessage).toHaveBeenCalledWith({ message: 'Kính tròn?' }, 'user-1');

    await controller.getLatestConversation(request);
    expect(proxy.getLatestConversation).toHaveBeenCalledWith('user-1');

    await controller.eraseConversations(request);
    expect(proxy.eraseConversations).toHaveBeenCalledWith('user-1');
  });

  it.each([
    [{ message: '' }],
    [{ message: 'a'.repeat(501) }],
    [{ message: 'Chào', conversationId: 'abc' }],
    [{ message: 'Chào', userId: 'someone-else' }],
  ])('rejects the body %j', async (body) => {
    const pipe = new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true });
    await expect(
      pipe.transform(body, { type: 'body', metatype: SendChatMessageDto }),
    ).rejects.toThrow();
  });
});

describe('AdminChatController', () => {
  it.each(['getUsage', 'getUsageByUser'] as const)('%s requires an admin permission', (method) => {
    const handler = AdminChatController.prototype[method];
    expect(Reflect.getMetadata(GUARDS_METADATA, handler)).toEqual([JwtGuard, PermissionsGuard]);
    expect(Reflect.getMetadata(PERMISSIONS_KEY, handler)).toEqual(['order:manage']);
  });
});
