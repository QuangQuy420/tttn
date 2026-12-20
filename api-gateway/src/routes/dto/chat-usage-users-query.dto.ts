import { Matches } from 'class-validator';

/** `date` — one Vietnam calendar day, `YYYY-MM-DD`. */
export class ChatUsageUsersQueryDto {
  @Matches(/^\d{4}-\d{2}-\d{2}$/, { message: 'date phải có dạng YYYY-MM-DD' })
  date!: string;
}
