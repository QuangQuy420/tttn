import {
  findPaymentCode,
  isValidSepaySignature,
  parseSepayTransfer,
  signSepayBody,
} from './sepay-webhook';

const SECRET = 'test-secret';
const NOW = 1_800_000_000_000;
const TIMESTAMP = String(NOW / 1000);
const BODY = {
  id: 92704,
  gateway: 'Vietcombank',
  transactionDate: '2026-12-22 11:08:33',
  accountNumber: '1017588888',
  subAccount: '',
  code: null,
  content: 'MBVCB.123.dh12345678.CT tu 0123',
  transferType: 'in',
  description: '',
  transferAmount: 5000000,
  accumulated: 0,
  referenceCode: 'FT24012345678',
};
const raw = Buffer.from(JSON.stringify(BODY));

describe('isValidSepaySignature', () => {
  const signature = signSepayBody(SECRET, TIMESTAMP, raw);

  it('accepts the documented signature format', () => {
    expect(signature).toMatch(/^sha256=[0-9a-f]{64}$/);
    expect(isValidSepaySignature(SECRET, raw, signature, TIMESTAMP, NOW)).toBe(
      true,
    );
  });

  it.each([
    ['another secret', 'other', raw, signature, TIMESTAMP, NOW],
    ['a changed body', SECRET, Buffer.from('{}'), signature, TIMESTAMP, NOW],
    ['a missing signature', SECRET, raw, undefined, TIMESTAMP, NOW],
    ['a missing timestamp', SECRET, raw, signature, undefined, NOW],
    ['an old timestamp', SECRET, raw, signature, TIMESTAMP, NOW + 301_000],
    [
      'no configured secret',
      '',
      raw,
      signSepayBody('', TIMESTAMP, raw),
      TIMESTAMP,
      NOW,
    ],
  ])('rejects %s', (_name, secret, body, sig, timestamp, now) => {
    expect(isValidSepaySignature(secret, body, sig, timestamp, now)).toBe(
      false,
    );
  });
});

describe('parseSepayTransfer', () => {
  it('reads the documented payload', () => {
    expect(parseSepayTransfer(raw)).toMatchObject({
      id: 92704,
      subAccount: null,
      code: null,
      transferAmount: 5000000,
      referenceCode: 'FT24012345678',
    });
  });

  it.each(['not json', 'null', '{}', JSON.stringify({ ...BODY, id: '1' })])(
    'returns null for %s',
    (body) => {
      expect(parseSepayTransfer(Buffer.from(body))).toBeNull();
    },
  );
});

describe('findPaymentCode', () => {
  it('reads the code from the content when SePay found none', () => {
    expect(findPaymentCode(BODY, 'DH', 8)).toBe('DH12345678');
  });

  it("prefers SePay's own code", () => {
    expect(
      findPaymentCode({ code: 'DH00000001', content: 'DH12345678' }, 'DH', 8),
    ).toBe('DH00000001');
  });

  it('returns null when there is no full code', () => {
    expect(
      findPaymentCode({ code: null, content: 'DH1234 mua kinh' }, 'DH', 8),
    ).toBeNull();
  });
});
