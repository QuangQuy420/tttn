// One command to run the shop with SePay: checks this machine, starts the shop in Docker,
// then forwards SePay Test mode webhooks to it until Ctrl+C.
//   node infra/scripts/start-sepay.mjs           start everything
//   node infra/scripts/start-sepay.mjs --check   only report what is missing
// It is the normal shop (`docker compose up -d --build` in infra/) plus the webhook listener.
import { spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const infraDir = join(dirname(fileURLToPath(import.meta.url)), '..');
const rootDir = join(infraDir, '..');
const checkOnly = process.argv.includes('--check');

const REQUIRED = {
  SEPAY_WEBHOOK_SECRET: 'mã bí mật của webhook (HMAC-SHA256)',
  SEPAY_BANK: 'tên ngân hàng, ví dụ VietinBank',
  SEPAY_ACCOUNT_NUMBER: 'số tài khoản nhận tiền trong Test mode',
  SEPAY_ACCOUNT_HOLDER: 'tên chủ tài khoản',
};

function fail(lines) {
  console.error('\nChưa chạy được, còn thiếu:');
  for (const line of lines) console.error(`  - ${line}`);
  console.error('\nLàm xong thì chạy lại đúng lệnh này.');
  process.exit(1);
}

function readEnv(file) {
  const values = {};
  for (const line of readFileSync(file, 'utf8').split(/\r?\n/)) {
    const match = /^\s*([A-Z0-9_]+)\s*=(.*)$/.exec(line);
    if (match) values[match[1]] = match[2].trim().replace(/^(["'])(.*)\1$/, '$2');
  }
  return values;
}

function docker(args, options = {}) {
  return spawnSync('docker', args, { cwd: infraDir, encoding: 'utf8', ...options });
}

/** On Windows the CLI is a .cmd file, which only starts through a shell: pass fixed or checked text. */
function sepay(args, options = {}) {
  return spawnSync(['sepay', ...args].join(' '), { encoding: 'utf8', shell: true, ...options });
}

function createMissingEnvFiles() {
  const folders = [
    'infra', 'api-gateway', 'user-service', 'product-service', 'order-service',
    'payment-service', 'web', 'face-processing-service', 'recommendation-service',
  ];
  for (const folder of folders) {
    const target = join(rootDir, folder, '.env');
    if (existsSync(target)) continue;
    copyFileSync(join(rootDir, folder, '.env.example'), target);
    console.log(`Đã tạo ${folder}/.env từ file mẫu.`);
  }
}

/** Finds the webhook to listen to, or pushes what is missing to `problems`. */
function findWebhook(env, problems) {
  if (sepay(['--version']).status !== 0) {
    problems.push('SePay CLI. Cài bằng: npm install -g sepay-cli   rồi đăng nhập: sepay.cmd login (Mac/Linux: sepay login)');
    return null;
  }
  const result = sepay(['webhook', 'list', '--active', '1', '--per-page', '100', '--env', 'sandbox', '--json', '--no-input']);
  if (result.status === 4) {
    problems.push('Đăng nhập SePay: sepay.cmd login (Mac/Linux: sepay login)');
    return null;
  }
  if (result.status !== 0) {
    problems.push(`SePay CLI báo lỗi khi đọc webhook: ${(result.stderr || result.stdout || '').trim()}`);
    return null;
  }
  const hooks = JSON.parse(result.stdout || '[]').filter(
    (hook) => hook.delivery_mode === 'listen' && hook.authen_type === 'HMAC_SHA256',
  );
  if (env.SEPAY_WEBHOOK_ID) {
    const chosen = hooks.find((hook) => hook.id === env.SEPAY_WEBHOOK_ID);
    if (!chosen) problems.push('SEPAY_WEBHOOK_ID trong payment-service/.env không khớp webhook nào đang bật (loại "Nhận qua SePay CLI", HMAC-SHA256) của tài khoản SePay đang đăng nhập');
    return chosen ?? null;
  }
  if (hooks.length === 0) {
    problems.push('Webhook trên my.sepay.vn (Test mode): tạo một cái loại "Nhận qua SePay CLI", xác thực HMAC-SHA256');
    return null;
  }
  if (hooks.length > 1) {
    problems.push(`Có ${hooks.length} webhook phù hợp, ghi mã cái cần dùng vào dòng SEPAY_WEBHOOK_ID trong payment-service/.env: ${hooks.map((hook) => `${hook.name} = ${hook.id}`).join('; ')}`);
    return null;
  }
  return hooks[0];
}

const problems = [];
const dockerInfo = docker(['info', '--format', '{{.ServerVersion}}']);
if (dockerInfo.error) problems.push('Docker Desktop: chưa cài');
else if (dockerInfo.status !== 0) problems.push('Docker Desktop: chưa bật, mở lên và đợi nó chạy xong');

createMissingEnvFiles();
const paymentEnv = readEnv(join(rootDir, 'payment-service', '.env'));
for (const [key, meaning] of Object.entries(REQUIRED)) {
  if (!paymentEnv[key]) problems.push(`Dòng ${key} trong payment-service/.env: ${meaning}`);
}
const webhook = findWebhook(paymentEnv, problems);
if (problems.length > 0) fail(problems);
// The id comes from SePay's API: check it before it reaches a shell.
if (!/^[\w-]+$/.test(webhook.id)) throw new Error('Mã webhook không hợp lệ.');

console.log(`Đủ cấu hình. Webhook: ${webhook.name}`);
if (checkOnly) process.exit(0);

// Same precedence as Docker Compose: the shell wins over infra/.env.
const infraEnv = { ...readEnv(join(infraDir, '.env')), ...process.env };
const gatewayPort = Number(infraEnv.API_GATEWAY_PORT || 8080);
const webPort = Number(infraEnv.WEB_PORT || 3000);

console.log('Đang bật shop (lần đầu mất vài phút để build)...');
const up = docker(['compose', 'up', '-d', '--build', '--wait', '--wait-timeout', '600'], { stdio: 'inherit' });
if (up.status !== 0) {
  console.error('\nShop chưa bật được, xem dòng báo lỗi ở trên.');
  process.exit(1);
}

const products = await fetch(`http://localhost:${gatewayPort}/api/products?limit=1`);
if (products.ok && (await products.json()).data.length === 0) {
  console.log('Shop chưa có sản phẩm, đang nạp dữ liệu mẫu...');
  docker(['compose', 'exec', '-T', 'product-service', 'node', 'dist/seed.js'], { stdio: 'inherit' });
}

console.log(`
Shop: http://localhost:${webPort}
Đang nghe SePay. Để yên cửa sổ này khi thử thanh toán, bấm Ctrl+C để ngừng nghe (shop vẫn chạy).
`);
const listen = sepay(
  ['webhook', 'listen', '--env', 'sandbox', '--webhook', webhook.id,
    '--forward', `localhost:${gatewayPort}/api/payments/sepay/webhook`],
  { stdio: 'inherit' },
);
process.exit(listen.status ?? 0);
