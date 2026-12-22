import { MigrationInterface, QueryRunner } from 'typeorm';

/**
 * SePay bank transfers: the PENDING / REFUND_PENDING statuses, the code the customer writes in
 * the transfer content, and the table of transfers reported by SePay. Hand-written because
 * migration:generate handles enum value additions poorly; Postgres 16 allows `ADD VALUE` inside
 * the transaction as long as the new value is not used in the same run.
 */
export class AddSepayPayments1797897600000 implements MigrationInterface {
  name = 'AddSepayPayments1797897600000';

  public async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `ALTER TYPE "public"."payments_status_enum" ADD VALUE IF NOT EXISTS 'PENDING'`,
    );
    await queryRunner.query(
      `ALTER TYPE "public"."payments_status_enum" ADD VALUE IF NOT EXISTS 'REFUND_PENDING'`,
    );
    await queryRunner.query(
      `ALTER TABLE "payments" ADD "payment_code" character varying(20)`,
    );
    await queryRunner.query(
      `ALTER TABLE "payments" ADD CONSTRAINT "UQ_payments_payment_code" UNIQUE ("payment_code")`,
    );
    await queryRunner.query(
      `CREATE TABLE "sepay_transactions" ("sepay_id" bigint NOT NULL, "payment_id" uuid, "amount" numeric(19,2) NOT NULL, "content" text NOT NULL, "reference_code" character varying(100), "created_at" TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT now(), CONSTRAINT "PK_sepay_transactions" PRIMARY KEY ("sepay_id"))`,
    );
    await queryRunner.query(
      `CREATE INDEX "IDX_sepay_transactions_payment_id" ON "sepay_transactions" ("payment_id")`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    // The enum values are left in place: Postgres cannot drop a single enum value.
    await queryRunner.query(`DROP TABLE "sepay_transactions"`);
    await queryRunner.query(
      `ALTER TABLE "payments" DROP CONSTRAINT "UQ_payments_payment_code"`,
    );
    await queryRunner.query(
      `ALTER TABLE "payments" DROP COLUMN "payment_code"`,
    );
  }
}
