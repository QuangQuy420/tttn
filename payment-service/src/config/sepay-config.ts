import { Injectable } from '@nestjs/common';
import { ConfigService } from '@nestjs/config';

const DEFAULT_CODE_PREFIX = 'DH';
/** Digits after the prefix. SePay's default payment-code template accepts 6-8 characters. */
export const PAYMENT_CODE_DIGITS = 8;

/** SePay settings from env (see `.env.example`). Empty values mean "not configured". */
@Injectable()
export class SepayConfig {
  readonly webhookSecret: string;
  readonly bank: string;
  readonly accountNumber: string;
  readonly accountHolder: string;
  readonly codePrefix: string;
  /** Text some banks require before the code in the transfer content (e.g. `SEVQR`). */
  readonly contentPrefix: string;

  constructor(configService: ConfigService) {
    const read = (key: string): string =>
      (configService.get<string>(key) ?? '').trim();
    this.webhookSecret = read('SEPAY_WEBHOOK_SECRET');
    this.bank = read('SEPAY_BANK');
    this.accountNumber = read('SEPAY_ACCOUNT_NUMBER');
    this.accountHolder = read('SEPAY_ACCOUNT_HOLDER');
    this.contentPrefix = read('SEPAY_CONTENT_PREFIX');
    this.codePrefix = (
      read('SEPAY_CODE_PREFIX') || DEFAULT_CODE_PREFIX
    ).toUpperCase();
    if (!/^[A-Z]{2,5}$/.test(this.codePrefix)) {
      throw new Error('SEPAY_CODE_PREFIX must be 2-5 letters (A-Z).');
    }
  }

  /** Without all three, a transfer could never be confirmed, so SEPAY payments are refused. */
  get isConfigured(): boolean {
    return Boolean(this.webhookSecret && this.bank && this.accountNumber);
  }
}
