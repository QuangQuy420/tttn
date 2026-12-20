import type { Metadata } from "next";
import { InfoPage } from "@/components/common/InfoPage";
import { SHOP_POLICY } from "@/lib/shop-policy";

// Answers come from what the system really does and from the shop policy.
const QUESTIONS: { question: string; answer: string[] }[] = [
  {
    question: "Mình không biết mặt mình hợp gọng nào?",
    answer: ["Bạn không phải người duy nhất đâu. Ai cũng thấy mặt mình mỗi ngày nhưng ít ai gọi tên được dáng của nó. Bạn vào trang Phân tích khuôn mặt, tải lên hoặc chụp một ảnh chân dung, rồi xem dáng mặt của mình cùng những gọng hợp với dáng đó. Kết quả để tham khảo, máy vẫn có lúc nhận nhầm."],
  },
  {
    question: "Gửi ảnh mặt lên có an toàn không?",
    answer: ["Câu này nên hỏi lắm, vì đó là khuôn mặt của bạn. Ảnh chỉ dùng để phân tích tức thời, không lưu và không chia sẻ. Thứ được giữ lại là kết quả: dáng mặt, các số đo tỉ lệ và độ tin cậy."],
  },
  {
    question: "Bật camera thử kính, có ai xem được không?",
    answer: ["Không ai cả, chỉ có bạn và chiếc gương của mình. Phần thử kính chạy ngay trên trình duyệt của bạn, không có hình ảnh hay video nào được gửi lên máy chủ. Bạn cứ thử bao lâu tùy thích."],
  },
  {
    question: "Kính hỏng thì ai lo?",
    answer: SHOP_POLICY.bao_hanh,
  },
  {
    question: "Nhận kính rồi mà không ưng thì sao?",
    answer: SHOP_POLICY.doi_tra,
  },
  {
    question: "Nhiều mẫu quá, có ai chọn giúp mình không?",
    answer: ["Có. Bạn hỏi trợ lý AI ở góc màn hình, ví dụ “kính đen dưới 2 triệu”. Trợ lý tìm theo giá, dáng, màu, hãng và cho biết còn hàng hay không. AI có thể sai, nên bạn xem lại trang sản phẩm trước khi đặt nhé."],
  },
];

export const metadata: Metadata = { title: "Câu hỏi thường gặp | Smart Eyewear" };

export default function Faq() {
  return (
    <InfoPage title="Những điều bạn ngại hỏi" intro="Trước khi chọn một thứ sẽ ở trên gương mặt mình mỗi ngày, băn khoăn là chuyện rất bình thường. Chúng mình trả lời thật từng câu ở đây.">
      <div className="info-page__faq">
        {QUESTIONS.map(({ question, answer }) => (
          <details key={question}>
            <summary>{question}</summary>
            {answer.length === 1 ? (
              <p>{answer[0]}</p>
            ) : (
              <ul>
                {answer.map((line) => (
                  <li key={line}>{line}</li>
                ))}
              </ul>
            )}
          </details>
        ))}
      </div>
      <p className="info-page__closing">
        Còn điều gì chưa yên tâm, bạn cứ hỏi trợ lý AI ở góc màn hình. Không có câu hỏi nào là ngớ ngẩn cả.
      </p>
    </InfoPage>
  );
}
