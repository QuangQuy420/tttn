import {
  Column,
  CreateDateColumn,
  Entity,
  Index,
  PrimaryColumn,
} from 'typeorm';
import { numericTransformer } from '../transformers/numeric.transformer';

/**
 * `sepay_transactions` — one row per incoming bank transfer SePay reported. The primary key is
 * SePay's own transaction id, so a retried or replayed webhook can never be counted twice.
 * `payment_id` is null when no payment matched the transfer content (kept for manual checking).
 */
@Entity('sepay_transactions')
export class SepayTransaction {
  @PrimaryColumn({ name: 'sepay_id', type: 'bigint' })
  sepayId: string;

  @Index('IDX_sepay_transactions_payment_id')
  @Column({ name: 'payment_id', type: 'uuid', nullable: true })
  paymentId: string | null;

  @Column({
    type: 'numeric',
    precision: 19,
    scale: 2,
    transformer: numericTransformer,
  })
  amount: number;

  @Column({ type: 'text' })
  content: string;

  @Column({
    name: 'reference_code',
    type: 'varchar',
    length: 100,
    nullable: true,
  })
  referenceCode: string | null;

  @CreateDateColumn({ name: 'created_at', type: 'timestamptz' })
  createdAt: Date;
}
