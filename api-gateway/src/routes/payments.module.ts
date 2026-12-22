import { Module } from '@nestjs/common';
import { PaymentsProxyService } from '../services/payments-proxy.service';
import { PaymentsController } from './payments.controller';

/** Wires the bank-transfer routes to `payment-service`. */
@Module({
  controllers: [PaymentsController],
  providers: [PaymentsProxyService],
})
export class PaymentsModule {}
