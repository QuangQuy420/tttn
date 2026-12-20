import type { Metadata } from "next";
import Link from "next/link";
import { InfoPage } from "@/components/common/InfoPage";

export const metadata: Metadata = { title: "Cách hoạt động | Smart Eyewear" };

export default function HowItWorks() {
  return (
    <InfoPage
      title="Bốn bước tới chiếc kính của bạn"
      intro="Trên mạng có rất nhiều chiếc kính đẹp. Nhưng đẹp trong ảnh và đẹp trên gương mặt mình là hai chuyện khác nhau. Bốn bước này đưa bạn đi từ chuyện thứ nhất sang chuyện thứ hai."
    >
      <ol className="info-page__steps">
        <li>
          <h2>Nhìn lại khuôn mặt quen thuộc</h2>
          <p>
            Bạn nhìn khuôn mặt mình mỗi ngày, nhưng có khi chưa bao giờ biết nó thuộc dáng nào. Một
            ảnh chân dung sẽ cho biết mặt bạn gần với dáng nào nhất: tròn, vuông, oval, trái tim,
            kim cương hay dài. Máy có lúc nhận nhầm, nên kết quả là để tham khảo. Ảnh phân tích xong
            là thôi, không lưu lại.
          </p>
          <Link href="/face-analysis">Xem dáng mặt của mình</Link>
        </li>
        <li>
          <h2>Để những chiếc kính hợp mình tự tìm tới</h2>
          <p>
            Càng nhiều lựa chọn, càng khó chọn. Nên thay vì lướt hết cả cửa hàng, bạn nhận trước
            những gọng hợp dáng mặt và gu của mình, dựa trên các mẫu bạn đã xem, yêu thích, thử hoặc mua. Thích tự chọn thì lọc theo giá, hãng,
            dáng, màu và chất liệu.
          </p>
          <Link href="/">Xem các mẫu kính</Link>
        </li>
        <li>
          <h2>Gặp mình trong chiếc kính mới</h2>
          <p>
            Bật camera, chọn một gọng, rồi nghiêng trái, nghiêng phải như đứng trước gương. Không ai
            đứng cạnh giục. Thử tới mẫu thứ mười cũng chẳng phải ngại với ai. Hình ảnh ở lại trên máy của bạn, không gửi lên máy chủ.
          </p>
          <Link href="/try-on">Thử kính ngay</Link>
        </li>
        <li>
          <h2>Quyết định khi lòng đã chắc</h2>
          <p>
            Khi đã ưng, bạn thêm kính vào giỏ và đặt hàng. Đơn đi tới đâu, trang đơn hàng cho bạn
            biết tới đó.
          </p>
          <Link href="/orders">Đơn hàng của tôi</Link>
        </li>
      </ol>
      <p className="info-page__closing">
        Không cần vội. Chiếc kính hợp với bạn đáng để ngắm thêm một lần nữa.
      </p>
    </InfoPage>
  );
}
