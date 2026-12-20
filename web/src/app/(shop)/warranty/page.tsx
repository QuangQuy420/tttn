import type { Metadata } from "next";
import { InfoPage, InfoSection } from "@/components/common/InfoPage";
import { SHOP_POLICY } from "@/lib/shop-policy";

export const metadata: Metadata = { title: "Bảo hành và đổi trả | Smart Eyewear" };

export default function Warranty() {
  return (
    <InfoPage
      title="Sau khi bạn mở hộp kính"
      intro="Nhiều nơi nói rất hay trước khi bạn trả tiền. Chúng mình muốn nói rõ cả phần sau đó, khi chiếc kính đã nằm trên tay bạn. Chính sách chung của Smart Eyewear, áp dụng cho mọi hãng kính, không phải chính sách chính thức của hãng."
    >
      <InfoSection
        title="Bảo hành"
        lead="Chiếc kính theo bạn mỗi ngày, nên lỗi do khâu sản xuất thì không phải việc bạn phải gánh."
        items={SHOP_POLICY.bao_hanh}
      />
      <InfoSection
        title="Không bảo hành"
        lead="Có những điều chúng mình không lo được, và nói trước vẫn hơn để bạn hụt hẫng về sau."
        items={SHOP_POLICY.khong_bao_hanh}
      />
      <InfoSection
        title="Đổi trả"
        lead="Có khi đeo lên rồi mới biết là chưa phải. Không sao cả."
        items={SHOP_POLICY.doi_tra}
      />
      <InfoSection
        title="Bạn cần chuẩn bị"
        lead="Chỉ hai thứ thôi."
        items={SHOP_POLICY.can_chuan_bi}
      />
    </InfoPage>
  );
}
