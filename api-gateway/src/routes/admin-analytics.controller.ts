import {
  Body,
  Controller,
  Get,
  Param,
  Put,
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
import {
  ModelReportFilePipe,
  ModelVersionPipe,
} from '../common/pattern.pipe';
import { AdminAnalyticsProxyService } from '../services/admin-analytics-proxy.service';
import { ActivateModelDto } from './dto/activate-model.dto';
import {
  AnalyticsEventsQueryDto,
  AnalyticsRangeQueryDto,
  TopProductsQueryDto,
} from './dto/admin-analytics-query.dto';

const queryValidationPipe = new ValidationPipe({
  whitelist: true,
  forbidNonWhitelisted: true,
  transform: true,
});

const bodyValidationPipe = new ValidationPipe({
  whitelist: true,
  forbidNonWhitelisted: true,
});

/** Only the query values the caller actually sent (upstream applies the defaults). */
function definedParams(query: object): Record<string, unknown> {
  return Object.fromEntries(
    Object.entries(query).filter(([, value]) => value !== undefined),
  );
}

/**
 * Thin controller: delegates to `AdminAnalyticsProxyService` — no
 * forwarding/HTTP logic here. Info about the two AI models (face shape,
 * PreferenceScore): the active model, the version list, one version's
 * detail and report images, and the switch of the active version (the
 * only write; `X-User-Id` is taken from the verified JWT). Reuses
 * `order:manage` as the admin permission (no dedicated permission is
 * seeded yet).
 */
@Controller('api/admin/ai')
export class AdminAiController {
  constructor(
    private readonly adminAnalyticsProxyService: AdminAnalyticsProxyService,
  ) {}

  /**
   * `GET /api/admin/ai/face-shape-model` — returns info on the active face-shape
   * model.
   * Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key`.
   */
  @Get('face-shape-model')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getFaceShapeModel(): Promise<unknown> {
    return this.adminAnalyticsProxyService.getFaceShapeModelInfo();
  }

  /**
   * `GET /api/admin/ai/preference-model` — returns info on the active preference
   * model.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   */
  @Get('preference-model')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getPreferenceModel(): Promise<unknown> {
    return this.adminAnalyticsProxyService.getPreferenceModelInfo();
  }

  /**
   * `GET /api/admin/ai/face-shape-models` — lists the face-shape model versions.
   * Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key`.
   */
  @Get('face-shape-models')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  listFaceShapeModels(): Promise<unknown> {
    return this.adminAnalyticsProxyService.listFaceShapeModels();
  }

  /**
   * `GET /api/admin/ai/face-shape-models/:version` — returns one face-shape model
   * version.
   * Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key`.
   */
  @Get('face-shape-models/:version')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getFaceShapeModelVersion(
    @Param('version', ModelVersionPipe) version: string,
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.getFaceShapeModel(version);
  }

  /**
   * `GET /api/admin/ai/face-shape-models/:version/files/:name` — returns one report
   * image (`.png`) of a face-shape model version.
   * Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key`.
   */
  @Get('face-shape-models/:version/files/:name')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getFaceShapeModelFile(
    @Param('version', ModelVersionPipe) version: string,
    @Param('name', ModelReportFilePipe) name: string,
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.getFaceShapeModelFile(
      version,
      name,
    );
  }

  /**
   * `PUT /api/admin/ai/face-shape-models/active` — switches the active face-shape
   * model to the `version` in the body. Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key` and the admin's id as
   * `X-User-Id`.
   */
  @Put('face-shape-models/active')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(bodyValidationPipe)
  activateFaceShapeModel(
    @Body() body: ActivateModelDto,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.activateFaceShapeModel(
      body,
      request.user.userId,
    );
  }

  /**
   * `GET /api/admin/ai/preference-models` — lists the preference model versions.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   */
  @Get('preference-models')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  listPreferenceModels(): Promise<unknown> {
    return this.adminAnalyticsProxyService.listPreferenceModels();
  }

  /**
   * `GET /api/admin/ai/preference-models/:version` — returns one preference model
   * version.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   */
  @Get('preference-models/:version')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getPreferenceModelVersion(
    @Param('version', ModelVersionPipe) version: string,
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.getPreferenceModel(version);
  }

  /**
   * `GET /api/admin/ai/preference-models/:version/files/:name` — returns one report
   * image (`.png`) of a preference model version.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   */
  @Get('preference-models/:version/files/:name')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getPreferenceModelFile(
    @Param('version', ModelVersionPipe) version: string,
    @Param('name', ModelReportFilePipe) name: string,
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.getPreferenceModelFile(
      version,
      name,
    );
  }

  /**
   * `PUT /api/admin/ai/preference-models/active` — switches the active preference
   * model to the `version` in the body. Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key` and the admin's id as
   * `X-User-Id`.
   */
  @Put('preference-models/active')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(bodyValidationPipe)
  activatePreferenceModel(
    @Body() body: ActivateModelDto,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.adminAnalyticsProxyService.activatePreferenceModel(
      body,
      request.user.userId,
    );
  }
}

/**
 * Thin controller: delegates to `AdminAnalyticsProxyService`. Read-only
 * behavior statistics (recommendation-service) and the face-shape
 * distribution (face-processing-service), same `order:manage` convention
 * as `AdminAiController` above. Query params are validated here; the date
 * range rules (max 90 days, `from <= to`) are enforced upstream.
 */
@Controller('api/admin/analytics')
export class AdminAnalyticsController {
  constructor(
    private readonly adminAnalyticsProxyService: AdminAnalyticsProxyService,
  ) {}

  /**
   * `GET /api/admin/analytics/events/daily` — returns behavior event stats per day.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   * Query: `from`, `to`, `source`.
   */
  @Get('events/daily')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(queryValidationPipe)
  getDailyEvents(@Query() query: AnalyticsEventsQueryDto): Promise<unknown> {
    return this.adminAnalyticsProxyService.getDailyEvents(definedParams(query));
  }

  /**
   * `GET /api/admin/analytics/funnel` — returns the behavior event funnel stats.
   * Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   * Query: `from`, `to`, `source`.
   */
  @Get('funnel')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(queryValidationPipe)
  getFunnel(@Query() query: AnalyticsEventsQueryDto): Promise<unknown> {
    return this.adminAnalyticsProxyService.getFunnel(definedParams(query));
  }

  /**
   * `GET /api/admin/analytics/top-products` — returns the top products for one
   * event type. Access: permission `order:manage`.
   * Calls: recommendation-service with `X-Internal-Key`.
   * Query: `from`, `to`, `source`, `eventType`, `limit` (1 to 50).
   */
  @Get('top-products')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(queryValidationPipe)
  getTopProducts(@Query() query: TopProductsQueryDto): Promise<unknown> {
    return this.adminAnalyticsProxyService.getTopProducts(definedParams(query));
  }

  /**
   * `GET /api/admin/analytics/face-shapes` — returns the face-shape distribution.
   * Access: permission `order:manage`.
   * Calls: face-processing-service with `X-Internal-Key`.
   * Query: `from`, `to`.
   */
  @Get('face-shapes')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  @UsePipes(queryValidationPipe)
  getFaceShapes(@Query() query: AnalyticsRangeQueryDto): Promise<unknown> {
    return this.adminAnalyticsProxyService.getFaceShapeDistribution(
      definedParams(query),
    );
  }
}
