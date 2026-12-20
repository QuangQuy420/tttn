import { Module } from '@nestjs/common';
import { RecommendationProxyService } from '../services/recommendation-proxy.service';
import { ChatController } from './chat.controller';
import { RecommendationsController } from './recommendations.controller';

/**
 * Wires the `/api/recommendations` and `/api/chat` proxy routes to
 * `recommendation-service`, per the route table in README.md.
 */
@Module({
  controllers: [RecommendationsController, ChatController],
  providers: [RecommendationProxyService],
})
export class RecommendationsModule {}
