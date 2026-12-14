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
import { CategoriesService } from '../services/categories.service';
import { CreateCategoryDto } from './dto/create-category.dto';
import { CategoryResponseDto } from './dto/category-response.dto';
import { UpdateCategoryDto } from './dto/update-category.dto';
import { PaginationQueryDto } from './dto/pagination-query.dto';
import { Paginated } from '../common/api-response';

@Controller('categories')
export class CategoriesController {
  constructor(private readonly categoriesService: CategoriesService) {}

  /**
   * `GET /categories` — one page of categories. Public through the gateway.
   * Reads `ps_categories`.
   */
  @Get()
  findAll(
    @Query() query: PaginationQueryDto,
  ): Promise<Paginated<CategoryResponseDto>> {
    return this.categoriesService.findAll(query);
  }

  /**
   * `GET /categories/:id` — one category. 404 when it does not exist.
   * Reads `ps_categories`. The gateway does not route this path.
   */
  @Get(':id')
  findOne(
    @Param('id', ParseUUIDPipe) id: string,
  ): Promise<CategoryResponseDto> {
    return this.categoriesService.findOne(id);
  }

  /**
   * `POST /categories` — creates a category with a unique slug made from its name.
   * Access: the gateway requires `catalog:manage`. Writes `ps_categories`.
   */
  @Post()
  create(@Body() dto: CreateCategoryDto): Promise<CategoryResponseDto> {
    return this.categoriesService.create(dto);
  }

  /**
   * `PATCH /categories/:id` — renames a category and makes a new unique slug.
   * Access: the gateway requires `catalog:manage`. Writes `ps_categories`.
   * 404 when missing. No name in the body → returns the category unchanged.
   */
  @Patch(':id')
  update(
    @Param('id', ParseUUIDPipe) id: string,
    @Body() dto: UpdateCategoryDto,
  ): Promise<CategoryResponseDto> {
    return this.categoriesService.update(id, dto);
  }

  /**
   * `DELETE /categories/:id` — deletes a category. 409 while any product still uses it.
   * Access: the gateway requires `catalog:manage`. Writes `ps_categories`.
   */
  @Delete(':id')
  @HttpCode(204)
  async remove(@Param('id', ParseUUIDPipe) id: string): Promise<void> {
    await this.categoriesService.remove(id);
  }
}
