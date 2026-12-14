import {
  BadRequestException,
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
  UploadedFile,
  UseInterceptors,
} from '@nestjs/common';
import { FileInterceptor } from '@nestjs/platform-express';
import { ProductsService, toImageResponse } from '../services/products.service';
import { ProductImagesService } from '../services/product-images.service';
import { ListProductsQueryDto } from './dto/list-products-query.dto';
import { IncludeAllStatusesQueryDto } from './dto/include-all-statuses-query.dto';
import {
  ProductResponseDto,
  ProductImageResponseDto,
} from './dto/product-response.dto';
import { CreateProductDto } from './dto/create-product.dto';
import { UpdateProductDto } from './dto/update-product.dto';
import { UploadProductImageDto } from './dto/upload-product-image.dto';
import { SetImageThumbnailDto } from './dto/set-image-thumbnail.dto';
import { ImageKind } from '../db/enums/image-kind.enum';
import { Paginated } from '../common/api-response';

const ALLOWED_IMAGE_MIME_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024;

@Controller('products')
export class ProductsController {
  constructor(
    private readonly productsService: ProductsService,
    private readonly productImagesService: ProductImagesService,
  ) {}

  /**
   * `GET /products` — one filtered, sorted page of products (no stock numbers).
   * PUBLISHED only, unless `status` or `includeAllStatuses` is sent; the gateway
   * forwards those only for callers with `product:manage`.
   * Reads `ps_products`, `ps_product_variants`, `ps_product_images`.
   */
  @Get()
  findAll(
    @Query() query: ListProductsQueryDto,
  ): Promise<Paginated<ProductResponseDto>> {
    return this.productsService.findAll(query);
  }

  /**
   * `GET /products/slug/:slug` — one product by slug, with variants, stock and images.
   * 404 for a missing or non-PUBLISHED product, unless `includeAllStatuses=true`
   * (the gateway forwards it only for callers with `product:manage`).
   */
  // Declared before `:id` — a two-segment path never matches `:id`, but keeping the
  // literal route first makes the precedence explicit.
  @Get('slug/:slug')
  findOneBySlug(
    @Param('slug') slug: string,
    @Query() query: IncludeAllStatusesQueryDto,
  ): Promise<ProductResponseDto> {
    return this.productsService.findOneBySlug(slug, query);
  }

  /**
   * `GET /products/:id` — one product with variants, available stock and images.
   * 404 for a missing or non-PUBLISHED product, unless `includeAllStatuses=true`
   * (the gateway forwards it only for callers with `product:manage`).
   * order-service also calls it for prices and stock.
   */
  @Get(':id')
  findOne(
    @Param('id', ParseUUIDPipe) id: string,
    @Query() query: IncludeAllStatusesQueryDto,
  ): Promise<ProductResponseDto> {
    return this.productsService.findOne(id, query);
  }

  /**
   * `POST /products` — creates a product with a unique slug and a random SKU.
   * Access: the gateway requires `product:manage`. Writes `ps_products`.
   * 400 when the category or brand does not exist. Publishes no event.
   */
  @Post()
  create(@Body() dto: CreateProductDto): Promise<ProductResponseDto> {
    return this.productsService.create(dto);
  }

  /**
   * `PATCH /products/:id` — changes the given product fields. 404 when missing.
   * Access: the gateway requires `product:manage`. Writes `ps_products`.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Patch(':id')
  update(
    @Param('id', ParseUUIDPipe) id: string,
    @Body() dto: UpdateProductDto,
  ): Promise<ProductResponseDto> {
    return this.productsService.update(id, dto);
  }

  /**
   * `DELETE /products/:id` — soft-deletes a product. 404 when missing.
   * Access: the gateway requires `product:manage`. Writes `ps_products`.
   * Side effect: publishes `product.deleted` on `product-events`.
   */
  @Delete(':id')
  @HttpCode(HttpStatus.NO_CONTENT)
  remove(@Param('id', ParseUUIDPipe) id: string): Promise<void> {
    return this.productsService.remove(id);
  }

  /**
   * `POST /products/:id/images` — uploads one image (JPEG/PNG/WebP, max 5 MB) for the
   * product or one of its variants. Access: the gateway requires `product:manage`.
   * Side effect: stores the file in MinIO/S3, inserts into `ps_product_images`, then
   * publishes `product.updated` on `product-events`. A `TRY_ON` image must be a PNG.
   */
  @Post(':id/images')
  @UseInterceptors(
    FileInterceptor('file', { limits: { fileSize: MAX_IMAGE_SIZE_BYTES } }),
  )
  async uploadImage(
    @Param('id', ParseUUIDPipe) id: string,
    @Body() body: UploadProductImageDto,
    @UploadedFile() file: Express.Multer.File,
  ): Promise<ProductImageResponseDto> {
    if (!file) {
      throw new BadRequestException('Cần có tệp tin');
    }
    if (!ALLOWED_IMAGE_MIME_TYPES.includes(file.mimetype)) {
      throw new BadRequestException(
        `Tệp phải là 1 trong các định dạng: ${ALLOWED_IMAGE_MIME_TYPES.join(', ')}`,
      );
    }
    if (file.size > MAX_IMAGE_SIZE_BYTES) {
      throw new BadRequestException('Tệp phải nhỏ hơn hoặc bằng 5 MB');
    }

    // Checks the product (404) and the variant before anything is stored.
    const image = await this.productImagesService.uploadAndAttach(
      id,
      body.variantId ?? null,
      file,
      body.kind ?? ImageKind.GALLERY,
    );

    return toImageResponse(image);
  }

  /**
   * `PATCH /products/:id/images/:imageId` — makes this image the thumbnail of its group.
   * Access: the gateway requires `product:manage`. Writes `ps_product_images`.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Patch(':id/images/:imageId')
  async setImageThumbnail(
    @Param('id', ParseUUIDPipe) id: string,
    @Param('imageId', ParseUUIDPipe) imageId: string,
    @Body() body: SetImageThumbnailDto,
  ): Promise<ProductImageResponseDto> {
    if (!body.isThumbnail) {
      throw new BadRequestException('isThumbnail phải là true');
    }
    const image = await this.productImagesService.setThumbnail(id, imageId);

    return toImageResponse(image);
  }

  /**
   * `DELETE /products/:id/images/:imageId` — deletes the `ps_product_images` row, then
   * the stored file (best effort). Access: the gateway requires `product:manage`.
   * Side effect: publishes `product.updated` on `product-events`.
   */
  @Delete(':id/images/:imageId')
  @HttpCode(HttpStatus.NO_CONTENT)
  removeImage(
    @Param('id', ParseUUIDPipe) id: string,
    @Param('imageId', ParseUUIDPipe) imageId: string,
  ): Promise<void> {
    return this.productImagesService.remove(id, imageId);
  }
}
