// Sends a signed, FAKE SePay webhook to a local gateway — for testing without real money.
//   node scripts/simulate-sepay.mjs <payment code> <amount> [transaction id]
// Reads SEPAY_* from payment-service/.env. GATEWAY_URL overrides http://localhost:8080.
import { createHmac } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { parseEnv } from 'node:util';

const [code, amount, id = String(Date.now())] = process.argv.slice(2);
if (!code || !Number.isInteger(Number(amount)) || !Number.isInteger(Number(id))) {
  console.error('Usage: node scripts/simulate-sepay.mjs <payment code> <amount> [transaction id]');
  process.exit(1);
}

const env = parseEnv(readFileSync(new URL('../.env', import.meta.url), 'utf8'));
const gateway = process.env.GATEWAY_URL ?? 'http://localhost:8080';
if (!['localhost', '127.0.0.1'].includes(new URL(gateway).hostname)) {
  console.error('This script only talks to a local gateway.');
  process.exit(1);
}

const body = JSON.stringify({
  id: Number(id),
  gateway: env.SEPAY_BANK,
  transactionDate: new Date().toISOString().slice(0, 19).replace('T', ' '),
  accountNumber: env.SEPAY_ACCOUNT_NUMBER,
  subAccount: null,
  code: null,
  content: `${code} chuyen tien`,
  transferType: 'in',
  description: 'Giao dich gia lap',
  transferAmount: Number(amount),
  accumulated: 0,
  referenceCode: `SIM${id}`,
});
const timestamp = String(Math.floor(Date.now() / 1000));
const signature = createHmac('sha256', env.SEPAY_WEBHOOK_SECRET)
  .update(`${timestamp}.${body}`)
  .digest('hex');

const response = await fetch(`${gateway}/api/payments/sepay/webhook`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'X-SePay-Timestamp': timestamp,
    'X-SePay-Signature': `sha256=${signature}`,
  },
  body,
});
console.log(response.status, await response.text());
