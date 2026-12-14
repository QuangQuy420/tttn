import {
  Body,
  Controller,
  Delete,
  Get,
  Headers,
  Param,
  Patch,
  Post,
  Put,
  Query,
  Req,
  Res,
  UseGuards,
  UsePipes,
  ValidationPipe,
} from '@nestjs/common';
import { Request, Response } from 'express';
import { AuthenticatedUser, JwtGuard } from '../auth/jwt.guard';
import { RequirePermission } from '../auth/permissions.decorator';
import { PermissionsGuard } from '../auth/permissions.guard';
import { IsoDatePipe } from '../common/pattern.pipe';
import { UuidPipe } from '../common/uuid.pipe';
import { OrdersProxyService } from '../services/orders-proxy.service';
import { UpdateSagaSettingsDto } from './dto/update-saga-settings.dto';

/**
 * Thin controller: parses the incoming request and delegates to
 * `OrdersProxyService` — no forwarding/HTTP logic here. Every route is
 * self-service (a user only ever acts on their own cart), so `userId` is
 * always taken from the verified JWT (`request.user.userId`), never from a
 * client-supplied path or body field.
 */
@Controller('api/cart')
export class CartController {
  constructor(private readonly ordersProxyService: OrdersProxyService) {}

  /**
   * `GET /api/cart` — returns the signed-in user's cart.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Get()
  @UseGuards(JwtGuard)
  getCart(@Req() request: Request & { user: AuthenticatedUser }): Promise<unknown> {
    return this.ordersProxyService.getCart(request.user.userId);
  }

  /**
   * `POST /api/cart/items` — adds an item to the caller's cart.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Post('items')
  @UseGuards(JwtGuard)
  addItem(
    @Body() body: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.addCartItem(request.user.userId, body);
  }

  /**
   * `PUT /api/cart/items/:variantId` — updates the cart item of one variant.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Put('items/:variantId')
  @UseGuards(JwtGuard)
  updateItem(
    @Param('variantId', UuidPipe) variantId: string,
    @Body() body: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.updateCartItem(
      request.user.userId,
      variantId,
      body,
    );
  }

  /**
   * `DELETE /api/cart/items/:variantId` — removes one variant from the cart.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Delete('items/:variantId')
  @UseGuards(JwtGuard)
  removeItem(
    @Param('variantId', UuidPipe) variantId: string,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.removeCartItem(
      request.user.userId,
      variantId,
    );
  }

  /**
   * `POST /api/cart/refresh` — re-reads every cart item (price, stock and more)
   * from product-service and returns `{ cart, changedVariantIds }`.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Post('refresh')
  @UseGuards(JwtGuard)
  refreshCart(@Req() request: Request & { user: AuthenticatedUser }): Promise<unknown> {
    return this.ordersProxyService.refreshCart(request.user.userId);
  }

  /**
   * `DELETE /api/cart` — empties the caller's cart.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Delete()
  @UseGuards(JwtGuard)
  clearCart(@Req() request: Request & { user: AuthenticatedUser }): Promise<unknown> {
    return this.ordersProxyService.clearCart(request.user.userId);
  }
}

@Controller('api/orders')
export class OrdersController {
  constructor(private readonly ordersProxyService: OrdersProxyService) {}

  /**
   * `POST /api/orders/checkout` — creates an order for the signed-in user.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   * Passes on the optional `Idempotency-Key` header. Sets `Idempotent-Replayed:
   * true` when order-service replays a stored response.
   */
  @Post('checkout')
  @UseGuards(JwtGuard)
  async checkout(
    @Body() body: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
    @Res({ passthrough: true }) response: Response,
    @Headers('idempotency-key') idempotencyKey?: string,
  ): Promise<unknown> {
    const { data, replayed } = await this.ordersProxyService.checkout(
      request.user.userId,
      body,
      idempotencyKey,
    );
    if (replayed) {
      response.setHeader('Idempotent-Replayed', 'true');
    }
    return data;
  }

  /**
   * `GET /api/orders` — lists the caller's orders; the query string is passed on.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Get()
  @UseGuards(JwtGuard)
  findAll(
    @Query() query: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.getOrders(request.user.userId, query);
  }

  /**
   * `GET /api/orders/:id` — returns one of the caller's orders.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Get(':id')
  @UseGuards(JwtGuard)
  findOne(
    @Param('id', UuidPipe) id: string,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.getOrderDetail(request.user.userId, id);
  }

  /**
   * `POST /api/orders/:id/cancel` — cancels one of the caller's orders.
   * Access: signed-in (`JwtGuard`); `userId` comes from the JWT. Calls: order-service.
   */
  @Post(':id/cancel')
  @UseGuards(JwtGuard)
  cancel(
    @Param('id', UuidPipe) id: string,
    @Body() body: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.cancelOrder(request.user.userId, id, body);
  }
}

/**
 * Thin controller: parses the incoming request and delegates to
 * `OrdersProxyService` — no forwarding/HTTP logic here. Proxies
 * order-service's `/api/v1/admin/orders` routes, which return/act on ANY
 * order regardless of owner (unlike `OrdersController` above, which is
 * self-service). Every route requires the caller to currently hold
 * `order:manage` (checked live against user-service, see
 * `PermissionsGuard`).
 *
 * Route order matters: `summary` must be declared before `:id` — NestJS
 * matches routes in registration order, and a literal `/summary` request
 * would otherwise be swallowed by the `:id` pattern (`id="summary"`, which
 * order-service can't parse as a UUID).
 */
@Controller('api/admin/orders')
export class AdminOrdersController {
  constructor(private readonly ordersProxyService: OrdersProxyService) {}

  /**
   * `GET /api/admin/orders` — lists the orders of all users.
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get()
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  findAll(@Query() query: Record<string, unknown>): Promise<unknown> {
    return this.ordersProxyService.getAdminOrders(query);
  }

  /**
   * `GET /api/admin/orders/summary` — returns a summary of all orders.
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get('summary')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  summary(): Promise<unknown> {
    return this.ordersProxyService.getAdminOrdersSummary();
  }

  /**
   * `GET /api/admin/orders/:id` — returns any order by id.
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get(':id')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  findOne(@Param('id', UuidPipe) id: string): Promise<unknown> {
    return this.ordersProxyService.getAdminOrderDetail(id);
  }

  /**
   * `PATCH /api/admin/orders/:id/status` — changes the status of any order.
   * Access: permission `order:manage`. Calls: order-service, with the admin's id as
   * `X-User-Id`.
   */
  @Patch(':id/status')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  updateStatus(
    @Param('id', UuidPipe) id: string,
    @Body() body: Record<string, unknown>,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.updateOrderStatusAdmin(
      id,
      request.user.userId,
      body,
    );
  }
}

/**
 * Thin controller: parses the incoming request and delegates to
 * `OrdersProxyService` — no forwarding/HTTP logic here. Proxies
 * order-service's `/api/v1/admin/saga-logs` routes (checkout saga audit
 * trail), same "any order regardless of owner" + `order:manage` convention
 * as `AdminOrdersController` above.
 */
@Controller('api/admin/saga-logs')
export class AdminSagaLogsController {
  constructor(private readonly ordersProxyService: OrdersProxyService) {}

  /**
   * `GET /api/admin/saga-logs/days` — lists the days that have checkout saga logs.
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get('days')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getDays(@Query() query: Record<string, unknown>): Promise<unknown> {
    return this.ordersProxyService.getSagaLogDays(query);
  }

  /**
   * `GET /api/admin/saga-logs/days/:date` — lists the orders with saga logs on one
   * day (`YYYY-MM-DD`).
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get('days/:date')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getOrdersForDay(
    @Param('date', IsoDatePipe) date: string,
    @Query() query: Record<string, unknown>,
  ): Promise<unknown> {
    return this.ordersProxyService.getSagaLogsForDay(date, query);
  }

  /**
   * `GET /api/admin/saga-logs/orders/:orderId` — returns the saga logs of one order.
   * Access: permission `order:manage`. Calls: order-service.
   */
  @Get('orders/:orderId')
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('order:manage')
  getOrderLogs(
    @Param('orderId', UuidPipe) orderId: string,
    @Query() query: Record<string, unknown>,
  ): Promise<unknown> {
    return this.ordersProxyService.getOrderSagaLogs(orderId, query);
  }
}

/**
 * Thin controller: parses the incoming request and delegates to
 * `OrdersProxyService` — no forwarding/HTTP logic here. Proxies
 * order-service's `/api/v1/admin/saga-settings` routes (the checkout saga
 * reconciliation job's live retry config), same "no in-service permission
 * guard, trusts the gateway" convention as `AdminSagaLogsController` above,
 * but gated by its own `saga-settings:manage` permission rather than
 * `order:manage`.
 */
@Controller('api/admin/saga-settings')
export class AdminSagaSettingsController {
  constructor(private readonly ordersProxyService: OrdersProxyService) {}

  /**
   * `GET /api/admin/saga-settings` — returns the live settings of the saga
   * reconciliation job.
   * Access: permission `saga-settings:manage`. Calls: order-service.
   */
  @Get()
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('saga-settings:manage')
  getSettings(): Promise<unknown> {
    return this.ordersProxyService.getSagaSettings();
  }

  /**
   * `PUT /api/admin/saga-settings` — updates the settings of the saga
   * reconciliation job. The body is checked by `UpdateSagaSettingsDto`.
   * Access: permission `saga-settings:manage`. Calls: order-service, with the admin's id
   * as `X-User-Id`.
   */
  @Put()
  @UseGuards(JwtGuard, PermissionsGuard)
  @RequirePermission('saga-settings:manage')
  @UsePipes(
    new ValidationPipe({
      whitelist: true,
      forbidNonWhitelisted: true,
      transform: true,
      transformOptions: { enableImplicitConversion: true },
    }),
  )
  updateSettings(
    @Body() body: UpdateSagaSettingsDto,
    @Req() request: Request & { user: AuthenticatedUser },
  ): Promise<unknown> {
    return this.ordersProxyService.updateSagaSettings(
      body,
      request.user.userId,
    );
  }
}
