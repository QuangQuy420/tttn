import { Controller, Get } from '@nestjs/common';
import { SkipEnvelope } from '../common/skip-envelope.decorator';

/**
 * Plain, no-auth health endpoint — consumed by infra's docker-compose healthcheck, so it
 * keeps the bare `{ status: 'ok' }` body (no envelope).
 */
@Controller('health')
@SkipEnvelope()
export class HealthController {
  /** `GET /health` — returns `{ status: 'ok' }`; no auth, no DB check. */
  @Get()
  check(): { status: 'ok' } {
    return { status: 'ok' };
  }
}
