-- Bank-transfer (SEPAY) orders wait for the customer's money until this time; NULL for every other
-- payment method. SagaReconciliationJob cancels the order and releases its stock afterwards.
ALTER TABLE orders
    ADD COLUMN payment_deadline TIMESTAMP;
