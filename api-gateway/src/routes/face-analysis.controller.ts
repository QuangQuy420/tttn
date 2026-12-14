import {
  Controller,
  Delete,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  Post,
  Query,
  Req,
  UploadedFile,
  UseGuards,
} from '@nestjs/common';
import { Request } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { RateLimitTier } from '../auth/rate-limit';
import { RequiredFilePipe, SingleFileUpload } from '../common/file-upload';
import { UuidPipe } from '../common/uuid.pipe';
import { FaceAnalysisProxyService } from '../services/face-analysis-proxy.service';

/**
 * Thin controller: parses the incoming multipart request and delegates to
 * `FaceAnalysisProxyService` — no forwarding/HTTP logic here.
 */
@Controller('api/face-analysis')
export class FaceAnalysisController {
  constructor(private readonly faceAnalysisProxyService: FaceAnalysisProxyService) {}

  /**
   * `POST /api/face-analysis/analyze` — sends one face photo to find the face shape.
   * Access: signed-in (`JwtGuard`), on the `faceAnalyze` rate-limit tier.
   * Takes a multipart `file` (max 10 MB).
   * Calls: face-processing-service (`/analyze`) with `X-User-Id`.
   */
  @Post('analyze')
  @RateLimitTier('faceAnalyze')
  @UseGuards(JwtGuard)
  @SingleFileUpload(10)
  analyze(
    @UploadedFile(RequiredFilePipe) file: Express.Multer.File,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.faceAnalysisProxyService.analyzeFace(file, request.user.userId);
  }

  /**
   * `GET /api/face-analysis/history` — lists the caller's past face analyses.
   * Access: signed-in (`JwtGuard`).
   * Calls: face-processing-service (`/analyses`) with `X-User-Id`.
   */
  @Get('history')
  @UseGuards(JwtGuard)
  history(
    @Query() query: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.faceAnalysisProxyService.getHistory(request.user.userId, query);
  }

  /**
   * `DELETE /api/face-analysis/history/:id` — deletes one of the caller's face
   * analyses. Returns 204.
   * Access: signed-in (`JwtGuard`). Calls: face-processing-service with `X-User-Id`.
   */
  @Delete('history/:id')
  @UseGuards(JwtGuard)
  @HttpCode(HttpStatus.NO_CONTENT)
  deleteHistoryItem(
    @Param('id', UuidPipe) id: string,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.faceAnalysisProxyService.deleteHistoryItem(id, request.user.userId);
  }
}
