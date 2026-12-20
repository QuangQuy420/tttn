import { Module } from '@nestjs/common';
import { ChatProxyService } from '../services/chat-proxy.service';
import { AdminChatController, ChatController } from './chat.controller';

/** Wires `/api/chat/*` and `/api/admin/chat/*` to `chat-service`. */
@Module({
  controllers: [ChatController, AdminChatController],
  providers: [ChatProxyService],
})
export class ChatModule {}
