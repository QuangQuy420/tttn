import { Body, Controller, Post, UseGuards } from '@nestjs/common';
import { RateLimitTier } from '../auth/rate-limit';
import { OptionalJwtGuard } from '../auth/optional-jwt.guard';
import { RecommendationProxyService } from '../services/recommendation-proxy.service';

/**
 * Thin controller: forwards the AI chat request to
 * `RecommendationProxyService` — no forwarding/HTTP logic here.
 */
@Controller('api/chat')
export class ChatController {
  constructor(private readonly recommendationProxyService: RecommendationProxyService) {}

  /**
   * `POST /api/chat` — returns the AI consultant's reply and suggested products
   * for the recent message history in the body.
   * Access: public; optional JWT (only used as the rate-limit key).
   * Rate limit: `chat` tier. Calls: recommendation-service (`/chat`), no `X-User-Id`.
   */
  @Post()
  @UseGuards(OptionalJwtGuard)
  @RateLimitTier('chat')
  chat(@Body() body: Record<string, unknown>): Promise<unknown> {
    return this.recommendationProxyService.chat(body);
  }
}
