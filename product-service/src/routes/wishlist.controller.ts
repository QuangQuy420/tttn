import {
  Controller,
  Delete,
  Get,
  HttpCode,
  HttpStatus,
  Param,
  ParseUUIDPipe,
  Post,
  Query,
} from '@nestjs/common';
import { WishlistService } from '../services/wishlist.service';
import { PaginationQueryDto } from './dto/pagination-query.dto';
import { ProductResponseDto } from './dto/product-response.dto';
import { CurrentUserId } from './request-user.decorator';
import { Paginated } from '../common/api-response';

@Controller('wishlist')
export class WishlistController {
  constructor(private readonly wishlistService: WishlistService) {}

  /**
   * `GET /wishlist` — one page of the caller's liked PUBLISHED products, newest first.
   * Access: trusts `X-User-Id` from the gateway. Reads `ps_wishlist_items`.
   */
  @Get()
  list(
    @CurrentUserId() userId: string,
    @Query() query: PaginationQueryDto,
  ): Promise<Paginated<ProductResponseDto>> {
    return this.wishlistService.list(userId, query);
  }

  /** Every liked product id, unpaginated on purpose — used only to paint the ❤ state. */
  @Get('product-ids')
  productIds(@CurrentUserId() userId: string): Promise<string[]> {
    return this.wishlistService.productIds(userId);
  }

  /**
   * `POST /wishlist/:productId` — likes a PUBLISHED product; liking twice is a no-op.
   * Access: trusts `X-User-Id` from the gateway. Writes `ps_wishlist_items`.
   * Side effect: a new like publishes `LIKE` on `behavior-events`.
   */
  @Post(':productId')
  add(
    @CurrentUserId() userId: string,
    @Param('productId', ParseUUIDPipe) productId: string,
  ): Promise<{ created: boolean }> {
    return this.wishlistService.add(userId, productId);
  }

  /**
   * `DELETE /wishlist/:productId` — removes a like; always 204.
   * Access: trusts `X-User-Id` from the gateway. Writes `ps_wishlist_items`.
   * Side effect: publishes `UNLIKE` on `behavior-events` only when a row was removed.
   */
  @Delete(':productId')
  @HttpCode(HttpStatus.NO_CONTENT)
  async remove(
    @CurrentUserId() userId: string,
    @Param('productId', ParseUUIDPipe) productId: string,
  ): Promise<void> {
    await this.wishlistService.remove(userId, productId);
  }
}
