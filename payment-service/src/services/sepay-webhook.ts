import { createHmac, timingSafeEqual } from 'crypto';

/** SePay's replay window for `X-SePay-Timestamp`. */
const MAX_CLOCK_SKEW_SECONDS = 300;

/** The fields of SePay's webhook body this service uses. */
export interface SepayTransfer {
  id: number;
  accountNumber: string;
  subAccount: string | null;
  code: string | null;
  content: string;
  transferType: string;
  transferAmount: number;
  referenceCode: string | null;
}

/** `sha256=HMAC_SHA256(secret, "{timestamp}.{raw body}")`, as documented by SePay. */
export function signSepayBody(
  secret: string,
  timestamp: string,
  rawBody: Buffer,
): string {
  const digest = createHmac('sha256', secret)
    .update(`${timestamp}.`)
    .update(rawBody)
    .digest('hex');
  return `sha256=${digest}`;
}

export function isValidSepaySignature(
  secret: string,
  rawBody: Buffer,
  signature: string | undefined,
  timestamp: string | undefined,
  nowMs: number = Date.now(),
): boolean {
  if (!secret || !signature || !timestamp || !/^\d{1,12}$/.test(timestamp)) {
    return false;
  }
  if (Math.abs(nowMs / 1000 - Number(timestamp)) > MAX_CLOCK_SKEW_SECONDS) {
    return false;
  }
  const expected = Buffer.from(signSepayBody(secret, timestamp, rawBody));
  const actual = Buffer.from(signature);
  return expected.length === actual.length && timingSafeEqual(expected, actual);
}

/** Returns `null` when the body does not have the documented shape. */
export function parseSepayTransfer(rawBody: Buffer): SepayTransfer | null {
  let body: Record<string, unknown> | null;
  try {
    body = JSON.parse(rawBody.toString('utf8')) as Record<
      string,
      unknown
    > | null;
  } catch {
    return null;
  }
  if (
    typeof body !== 'object' ||
    body === null ||
    !Number.isSafeInteger(body.id) ||
    !Number.isSafeInteger(body.transferAmount) ||
    (body.transferAmount as number) < 0 ||
    typeof body.accountNumber !== 'string' ||
    typeof body.content !== 'string' ||
    typeof body.transferType !== 'string'
  ) {
    return null;
  }
  const optional = (value: unknown): string | null =>
    typeof value === 'string' && value !== '' ? value : null;
  return {
    id: body.id as number,
    accountNumber: body.accountNumber,
    subAccount: optional(body.subAccount),
    code: optional(body.code),
    content: body.content,
    transferType: body.transferType,
    transferAmount: body.transferAmount as number,
    referenceCode: optional(body.referenceCode)?.slice(0, 100) ?? null,
  };
}

/**
 * Finds our payment code in a transfer: SePay's own `code` first, then the raw content (SePay
 * sends `code: null` when its payment-code template is not set up for our prefix).
 */
export function findPaymentCode(
  transfer: Pick<SepayTransfer, 'code' | 'content'>,
  prefix: string,
  digits: number,
): string | null {
  const pattern = new RegExp(`${prefix}\\d{${digits}}`, 'i');
  const match =
    pattern.exec(transfer.code ?? '') ?? pattern.exec(transfer.content);
  return match ? match[0].toUpperCase() : null;
}
