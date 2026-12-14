import {
  Body,
  Controller,
  Delete,
  HttpCode,
  HttpStatus,
  Param,
  ParseUUIDPipe,
  Patch,
  Post,
} from '@nestjs/common';
import { ProductVariantsService } from '../services/product-variants.service';
import { ProductVariantResponseDto } from './dto/product-response.dto';
import { CreateVariantDto } from './dto/create-variant.dto';
import { UpdateVariantDto } from './dto/update-variant.dto';

/**
 * Thin controller, mirrors `ProductsController`'s `:id/images` nesting — parses the request
 * and delegates to `ProductVariantsService`, which owns `ps_product_variants` including
 * its stock quantities.
 */
@Controller('products/:productId/variants')
export class ProductVariantsController {
  constructor(private readonly variantsService: ProductVariantsService) {}

  /**
   * `POST /products/:productId/variants` — adds a color/size variant with its stock.
   * Access: the gateway requires `product:manage`. Writes `ps_product_variants`.
   * 404 for an unknown product, 409 for a duplicate color + size.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Post()
  create(
    @Param('productId', ParseUUIDPipe) productId: string,
    @Body() dto: CreateVariantDto,
  ): Promise<ProductVariantResponseDto> {
    return this.variantsService.create(productId, dto);
  }

  /**
   * `PATCH /products/:productId/variants/:variantId` — changes a variant and/or its
   * available stock. Access: the gateway requires `product:manage`.
   * Writes `ps_product_variants`. 404 when the variant is not on this product.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Patch(':variantId')
  update(
    @Param('productId', ParseUUIDPipe) productId: string,
    @Param('variantId', ParseUUIDPipe) variantId: string,
    @Body() dto: UpdateVariantDto,
  ): Promise<ProductVariantResponseDto> {
    return this.variantsService.update(productId, variantId, dto);
  }

  /**
   * `DELETE /products/:productId/variants/:variantId` — soft-deletes a variant.
   * Access: the gateway requires `product:manage`. 409 while an order holds its stock.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Delete(':variantId')
  @HttpCode(HttpStatus.NO_CONTENT)
  remove(
    @Param('productId', ParseUUIDPipe) productId: string,
    @Param('variantId', ParseUUIDPipe) variantId: string,
  ): Promise<void> {
    return this.variantsService.remove(productId, variantId);
  }
}
