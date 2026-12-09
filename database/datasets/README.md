# Sample Banking Datasets & Engineering Expectations

This directory documents and mirrors the **three logically distinct banking datasets** seeded into MySQL by [database/schema.sql](../schema.sql) and [database/seed.sql](../seed.sql).

---

## Logically Distinct Datasets

### 1. Customer and Branch Information (`branch` + `customer_information`)
- **Entities:** 8 regional bank branches (`branch`) and 64 customer profiles (`customer_information`) across `Retail`, `SME`, and `Corporate` segments.
- **Relationships:** `customer_information.branch_id` references `branch.branch_id` (`fk_customer_branch`).
- **Key Attributes:** Branch code/name/city/region/manager, customer segment, risk rating (`Low`, `Medium`, `High`), KYC verification status, monthly income (USD), and PII-protected contact fields (`email`, `phone`).

### 2. Onboarding Applications (`customer_onboarding`)
- **Entities:** 64 onboarding workflow applications tracking application lifecycle from submission to decision.
- **Relationships:**
  - `customer_onboarding.customer_id` references `customer_information.customer_id` (`fk_onboarding_customer`).
  - `customer_onboarding.branch_id` references `branch.branch_id` (`fk_onboarding_branch`).
- **Key Attributes:** `application_code`, `onboarding_status` (`Approved`, `Rejected`, `Pending`, `Under Review`), `onboarding_channel` (`Branch`, `Digital`, `Partner`, `Relationship Manager`), `kyc_stage`, `application_date`, `decision_date`, `processing_days`, `rejection_reason`, and `assigned_officer`.

### 3. Transactions (`transaction`)
- **Entities:** 90 customer banking transactions spanning June–December 2026.
- **Relationships:**
  - `transaction.customer_id` references `customer_information.customer_id` (`fk_tx_customer`).
  - `transaction.branch_id` references `branch.branch_id` (`fk_tx_branch`).
- **Key Attributes:** `reference_code`, `transaction_date`, `transaction_type` (`Deposit`, `Withdrawal`, `Transfer`, `Payment`, `Loan Disbursement`, `FX`), `amount` (`> 0`), `currency`, `channel` (`Mobile`, `Web`, `Branch`, `ATM`), and `status` (`Completed`, `Pending`, `Failed`, `Reversed`).

---

## Engineering Expectations

1. **Referential Integrity:** All child records enforce `ON UPDATE CASCADE` and `ON DELETE RESTRICT` foreign keys in MySQL. No orphaned `customer_id` or `branch_id` references exist.
2. **Temporal & Business Consistency:**
   - Every `decision_date` is on or after `application_date`.
   - Only `Approved` customers generate banking transactions, and every `transaction_date` occurs on or after the customer's `onboarding_date`.
   - Transaction amounts satisfy `CHECK (amount > 0)`.
3. **Analytical Realism:**
   - Branch rejection rates vary realistically (e.g., Miami Brickell at 80%, Chicago Loop at ~44%, Manhattan & Seattle at 0%) so branch risk rankings are meaningful.
   - Multi-month (`2026-06` to `2026-12`) distributions across `Retail`, `SME`, and `Corporate` support time-series line charts and segment comparisons.
   - Distinct Corporate, SME, and Retail transaction tiers yield clear Top-N customer rankings.
4. **Idempotent Seeding & Guardrails:**
   - `seed.sql` is idempotent (`TRUNCATE` under controlled FK reset) and safe to re-run.
   - Runtime analytical access uses a `SELECT`-only MySQL user (`analyst_readonly`), single-statement `SELECT`/`WITH` AST validation, automatic `LIMIT` capping, and PII masking (`email`, `phone`).
