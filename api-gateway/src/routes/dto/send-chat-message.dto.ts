import { IsNotEmpty, IsOptional, IsString, IsUUID, MaxLength } from 'class-validator';

/** Body of `POST /api/chat/messages`. There is no user id: it comes from the JWT. */
export class SendChatMessageDto {
  @IsString({ message: 'message phải là chuỗi' })
  @IsNotEmpty({ message: 'Bạn chưa nhập câu hỏi.' })
  @MaxLength(500, { message: 'Câu hỏi tối đa 500 ký tự.' })
  message!: string;

  /** Missing = start a new conversation. */
  @IsOptional()
  @IsUUID(undefined, { message: 'conversationId phải là UUID' })
  conversationId?: string;
}
