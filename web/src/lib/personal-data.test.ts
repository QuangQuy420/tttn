import { findPersonalData } from "./personal-data";

it.each([
  ["Gọi mình số 0901234567 nhé", "số điện thoại"],
  ["sđt +84 901 234 567", "số điện thoại"],
  ["0901.234.567", "số điện thoại"],
  ["mail an.nguyen@gmail.com nha", "email"],
  ["CCCD 079201001234", "số CCCD, số tài khoản hoặc số thẻ"],
  ["stk 12345678 VCB", "số CCCD, số tài khoản hoặc số thẻ"],
  ["thẻ 4111 1111 1111 1111", "số CCCD, số tài khoản hoặc số thẻ"],
  ["Giao tới 12/3 đường Lê Lợi, quận 1", "địa chỉ nhà"],
  ["Địa chỉ của mình là 45 Nguyễn Trãi", "địa chỉ nhà"],
])("finds personal data in %j", (text, label) => {
  expect(findPersonalData(text)).toEqual([label]);
});

it.each([
  "Kính dưới 2.000.000đ",
  "Giá 2000000 thôi",
  "Từ 1.290.000đ đến 1.990.000đ",
  "Carrera CA7252 Round còn hàng không?",
  "Gọng size 52 đường kính tròng bao nhiêu?",
  "Bảo hành 12 tháng hả?",
  "Shop có 3 phong cách nào?",
  "Địa chỉ shop ở đâu?",
])("lets %j through", (text) => {
  expect(findPersonalData(text)).toEqual([]);
});
