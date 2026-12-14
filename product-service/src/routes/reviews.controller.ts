import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  ParseUUIDPipe,
  Patch,
  Post,
  Query,
} from '@nestjs/common';
import { ReviewsService } from '../services/reviews.service';
import {
  IncludeAllStatusesQueryDto,
  ListProductReviewsQueryDto,
} from './dto/include-all-statuses-query.dto';
import { ListReviewsQueryDto } from './dto/list-reviews-query.dto';
import { CreateReviewDto } from './dto/create-review.dto';
import { UpdateReviewDto } from './dto/update-review.dto';
import { UpdateReviewStatusDto } from './dto/update-review-status.dto';
import {
  AdminReviewResponseDto,
  ReviewResponseDto,
  ReviewSummaryResponseDto,
} from './dto/review-response.dto';
import { CurrentUserId, CurrentUserName } from './request-user.decorator';
import { Paginated } from '../common/api-response';

/**
 * Public review reads, the caller's own review (`mine`), and admin moderation. Auth and the
 * `product:manage` permission for `admin/*` are enforced by api-gateway.
 */
@Controller()
export class ReviewsController {
  constructor(private readonly reviewsService: ReviewsService) {}

  /**
   * `GET /products/:id/reviews/summary` — average rating, count and per-star counts.
   * Counts PUBLISHED reviews only. 404 for a missing or non-PUBLISHED product, unless
   * `includeAllStatuses=true`. Reads `ps_reviews`.
   */
  @Get('products/:id/reviews/summary')
  summary(
    @Param('id', ParseUUIDPipe) id: string,
    @Query() query: IncludeAllStatusesQueryDto,
  ): Promise<ReviewSummaryResponseDto> {
    return this.reviewsService.summary(id, query);
  }

  /**
   * `GET /products/:id/reviews` — one page of a product's PUBLISHED reviews, newest first.
   * 404 for a missing or non-PUBLISHED product, unless `includeAllStatuses=true`.
   * Reads `ps_reviews`.
   */
  @Get('products/:id/reviews')
  listForProduct(
    @Param('id', ParseUUIDPipe) id: string,
    @Query() query: ListProductReviewsQueryDto,
  ): Promise<Paginated<ReviewResponseDto>> {
    return this.reviewsService.listForProduct(id, query);
  }

  /** `data: null` when the caller hasn't reviewed this product. */
  @Get('products/:id/reviews/mine')
  findMine(
    @CurrentUserId() userId: string,
    @Param('id', ParseUUIDPipe) id: string,
  ): Promise<ReviewResponseDto | null> {
    return this.reviewsService.findMine(userId, id);
  }

  /**
   * `POST /products/:id/reviews` — adds the caller's review (one per product).
   * Access: trusts `X-User-Id` / `X-User-Name` from the gateway. 409 when already
   * reviewed. Calls order-service to check the purchase: 403 if not bought, 503 if down.
   * Writes `ps_reviews` and recomputes `ps_products.avg_rating` / `review_count`.
   */
  @Post('products/:id/reviews')
  create(
    @CurrentUserId() userId: string,
    @CurrentUserName() userName: string,
    @Param('id', ParseUUIDPipe) id: string,
    @Body() dto: CreateReviewDto,
  ): Promise<ReviewResponseDto> {
    return this.reviewsService.create(userId, userName, id, dto);
  }

  /**
   * `PATCH /products/:id/reviews/mine` — changes the caller's rating and/or comment.
   * Access: trusts `X-User-Id` from the gateway. 404 when no review, 403 when hidden.
   * Writes `ps_reviews` and recomputes `ps_products.avg_rating` / `review_count`.
   */
  @Patch('products/:id/reviews/mine')
  updateMine(
    @CurrentUserId() userId: string,
    @Param('id', ParseUUIDPipe) id: string,
    @Body() dto: UpdateReviewDto,
  ): Promise<ReviewResponseDto> {
    return this.reviewsService.updateMine(userId, id, dto);
  }

  /**
   * `DELETE /products/:id/reviews/mine` — deletes the caller's review.
   * Access: trusts `X-User-Id` from the gateway. 404 when no review, 403 when hidden.
   * Writes `ps_reviews` and recomputes `ps_products.avg_rating` / `review_count`.
   */
  @Delete('products/:id/reviews/mine')
  @HttpCode(HttpStatus.NO_CONTENT)
  deleteMine(
    @CurrentUserId() userId: string,
    @Param('id', ParseUUIDPipe) id: string,
  ): Promise<void> {
    return this.reviewsService.deleteMine(userId, id);
  }

  /**
   * `GET /admin/reviews` — one page of all reviews with product names, for moderation.
   * Access: the gateway requires `product:manage`. Optional `status` filter.
   * Reads `ps_reviews`.
   */
  @Get('admin/reviews')
  listAll(
    @Query() query: ListReviewsQueryDto,
  ): Promise<Paginated<AdminReviewResponseDto>> {
    return this.reviewsService.listAll(query);
  }

  /**
   * `PATCH /admin/reviews/:reviewId/status` — hides or shows a review.
   * Access: the gateway requires `product:manage`. 404 when missing.
   * Writes `ps_reviews` and recomputes `ps_products.avg_rating` / `review_count`.
   */
  @Patch('admin/reviews/:reviewId/status')
  setStatus(
    @Param('reviewId', ParseUUIDPipe) reviewId: string,
    @Body() dto: UpdateReviewStatusDto,
  ): Promise<ReviewResponseDto> {
    return this.reviewsService.setStatus(reviewId, dto.status);
  }
}
