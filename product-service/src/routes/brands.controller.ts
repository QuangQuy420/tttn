import {
  Body,
  Controller,
  Delete,
  Get,
  HttpCode,
  Param,
  ParseUUIDPipe,
  Patch,
  Post,
  Query,
} from '@nestjs/common';
import { BrandsService } from '../services/brands.service';
import { CreateBrandDto } from './dto/create-brand.dto';
import { BrandResponseDto } from './dto/brand-response.dto';
import { UpdateBrandDto } from './dto/update-brand.dto';
import { PaginationQueryDto } from './dto/pagination-query.dto';
import { Paginated } from '../common/api-response';

@Controller('brands')
export class BrandsController {
  constructor(private readonly brandsService: BrandsService) {}

  /**
   * `GET /brands` — one page of brands. Public through the gateway.
   * Reads `ps_brands`.
   */
  @Get()
  findAll(
    @Query() query: PaginationQueryDto,
  ): Promise<Paginated<BrandResponseDto>> {
    return this.brandsService.findAll(query);
  }

  /**
   * `GET /brands/:id` — one brand. 404 when it does not exist.
   * Reads `ps_brands`. The gateway does not route this path.
   */
  @Get(':id')
  findOne(@Param('id', ParseUUIDPipe) id: string): Promise<BrandResponseDto> {
    return this.brandsService.findOne(id);
  }

  /**
   * `POST /brands` — creates a brand. 409 when the name is taken (case-insensitive).
   * Access: the gateway requires `catalog:manage`. Writes `ps_brands`.
   */
  @Post()
  create(@Body() dto: CreateBrandDto): Promise<BrandResponseDto> {
    return this.brandsService.create(dto);
  }

  /**
   * `PATCH /brands/:id` — changes a brand's name, logo or description.
   * Access: the gateway requires `catalog:manage`. Writes `ps_brands`.
   * 404 when missing, 409 when the new name is taken.
   */
  @Patch(':id')
  update(
    @Param('id', ParseUUIDPipe) id: string,
    @Body() dto: UpdateBrandDto,
  ): Promise<BrandResponseDto> {
    return this.brandsService.update(id, dto);
  }

  /**
   * `DELETE /brands/:id` — deletes a brand. 409 while any product still uses it.
   * Access: the gateway requires `catalog:manage`. Writes `ps_brands`.
   */
  @Delete(':id')
  @HttpCode(204)
  async remove(@Param('id', ParseUUIDPipe) id: string): Promise<void> {
    await this.brandsService.remove(id);
  }
}
