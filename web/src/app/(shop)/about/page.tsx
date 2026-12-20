import type { Metadata } from "next";
import Link from "next/link";
import { InfoPage, InfoSection } from "@/components/common/InfoPage";

export const metadata: Metadata = { title: "Về chúng tôi | Smart Eyewear" };

// Every fact here is real: first commit 06/2026, face photos not stored and a
// face-shape model that is sometimes wrong.
export default function About() {
  return (
    <InfoPage
      title="Có những điều chỉ chiếc gương mới biết"
      intro="Lần đầu đeo một chiếc kính mới, ai cũng đứng trước gương lâu hơn bình thường một chút."
    >
      <div className="info-page__story">
        <p>
          Nghiêng trái. Nghiêng phải. Rồi tự hỏi: đây có phải là mình không?
        </p>
        <p>
          Chiếc kính nhỏ thôi, nhưng nó nằm ngay giữa khuôn mặt. Nó có mặt trong mọi tấm ảnh, mọi
          cuộc gặp, mọi lần có người nhìn vào mắt bạn. Chọn nó chưa bao giờ chỉ là chọn một món đồ.
        </p>
        <p>
          Vậy mà khi mua trên mạng, khoảnh khắc trước gương ấy biến mất. Chỉ còn một tấm ảnh sản
          phẩm, một cái giá, và một lần đánh cược.
        </p>

        <h2>Chúng mình muốn trả lại khoảnh khắc đó</h2>
        <p>
          Tháng 6 năm 2026, những dòng code đầu tiên của Smart Eyewear được viết ra. Chúng mình là
          Phan Quang Quý và Phạm Mạnh Đạt, hai sinh viên làm đồ án thực tập tốt nghiệp. Không có cửa
          hàng, không có kệ kính. Chỉ có một câu hỏi: làm sao để một người ngồi ở nhà vẫn được ngắm
          mình trong chiếc kính mới, trước khi quyết định?
        </p>
        <p>
          Từ câu hỏi đó mới có phần nhận dáng khuôn mặt, phần gợi ý gọng, và chiếc camera nơi gọng
          kính đi theo từng cái nghiêng đầu của bạn.
        </p>
      </div>

      <InfoSection
        title="Bạn được gì ở đây"
        items={[
          "Hiểu khuôn mặt mình: một ảnh chân dung cho biết bạn thuộc dáng nào.",
          "Đỡ mất thời gian: gợi ý gọng theo dáng mặt và gu của bạn.",
          "Đỡ mua nhầm: đeo thử qua camera ngay trên trình duyệt.",
          "Có chỗ để hỏi: trợ lý AI tư vấn kính và giải đáp chính sách.",
        ]}
      />

      <div className="info-page__story">
        <h2>Niềm tin bắt đầu từ sự thật</h2>
        <p>
          Một tấm ảnh khuôn mặt là thứ rất riêng. Bạn đưa nó cho chúng mình để được giúp, không phải
          để được giữ. Nên ảnh phân tích xong là thôi, chỉ kết quả ở lại.
        </p>
        <p>
          Và có những điều chúng mình muốn bạn nghe từ chính chúng mình. Đây là một đồ án, không phải
          cửa hàng đang kinh doanh. Tên các hãng kính thuộc về chủ sở hữu của hãng, còn chính sách bạn đọc
          ở đây là của shop demo này, không phải của hãng.
        </p>
        <p>
          Máy cũng có lúc nhận nhầm dáng mặt. Hãy xem gợi ý như lời của một người bạn đi cùng, còn
          người quyết định cuối cùng vẫn là bạn.
        </p>
        <p className="info-page__closing">
          Nếu có một chiếc kính khiến bạn nhìn mình lâu thêm một chút rồi mỉm cười, thì những tháng
          ngày làm trang này đã xứng đáng.
        </p>
        <p>Quý và Đạt</p>
      </div>
      <p>
        <Link href="/how-it-works">Xem bốn bước chọn kính</Link>
      </p>
    </InfoPage>
  );
}
