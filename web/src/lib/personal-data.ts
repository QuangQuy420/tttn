// Finds personal data in a chat question, so the widget can stop it before it leaves the browser.
// chat-service repeats the check (app/services/guard.py `find_personal_data`): keep both in step.

const EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/;
// 0 / +84 / 84 then 9 digits, with optional separators.
const PHONE = /(?<![\d.])(?:\+?84|0)(?:[\s.-]?\d){9}(?!\d)/;
// ID card or bank account (9+ digits in a row), card number in groups of 4. Prices are shorter.
const LONG_NUMBER = /(?<!\d)(?:\d{9,}|\d{4}(?:[ -]\d{4}){2,})(?!\d)/;

// The next two run on text without accents and punctuation.
const NAMED_NUMBER =
  /\b(?:stk|so tai khoan|cmnd|cmt|cccd|can cuoc|ho chieu|passport|otp|mat khau|password|so the) (?:\w+ ){0,3}\w*\d{4,}/;
// "12/3 đường Lê Lợi", "số nhà 12", "địa chỉ của mình là 12 ...". "Đường kính" is a diameter.
const ADDRESS =
  /\b(?:so nha \d|\d+[a-z]?(?: \d+[a-z]?)* (?:duong(?! kinh)|pho|hem|ngo|ngach|ap|thon) [a-z0-9]|dia chi (?:\w+ ){0,5}\d)/;

const CHECKS: [label: string, matches: (text: string, plain: string) => boolean][] = [
  ["email", (text) => EMAIL.test(text)],
  ["số điện thoại", (text) => PHONE.test(text)],
  ["số CCCD, số tài khoản hoặc số thẻ", (text, plain) => LONG_NUMBER.test(text.replace(PHONE, " ")) || NAMED_NUMBER.test(plain)],
  ["địa chỉ nhà", (_, plain) => ADDRESS.test(plain)],
];

function toPlain(text: string): string {
  return text
    .toLowerCase()
    .replace(/đ/g, "d")
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

// What was found, in Vietnamese ("số điện thoại"), or an empty list.
export function findPersonalData(text: string): string[] {
  const plain = toPlain(text);
  return CHECKS.filter(([, matches]) => matches(text, plain)).map(([label]) => label);
}
