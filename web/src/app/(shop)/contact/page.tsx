import type { Metadata } from "next";
import Link from "next/link";
import { InfoPage, InfoSection } from "@/components/common/InfoPage";

export const metadata: Metadata = { title: "Liên hệ | Smart Eyewear" };

export default function Contact() {
  return (
    <InfoPage
      title="Phía sau màn hình là hai con người"
      intro="Một trang web nhìn từ ngoài vào chỉ có chữ và hình. Nhưng từng nút bấm, từng dòng chữ ở đây đều có người đã ngồi nghĩ xem bạn sẽ cần gì."
    >
      <InfoSection
        title="Chúng mình là"
        lead="Hai sinh viên thực hiện đồ án thực tập tốt nghiệp này:"
        items={["Phan Quang Quý", "Phạm Mạnh Đạt"]}
      />
      <p>
        Nếu bạn đang phân vân giữa vài chiếc kính, hãy bắt đầu từ <Link href="/faq">câu hỏi thường gặp</Link> hoặc hỏi trợ lý AI
        ở góc màn hình.
      </p>
      <p className="info-page__closing">
        Cảm ơn bạn đã ghé qua và đọc tới tận đây.
      </p>
    </InfoPage>
  );
}
