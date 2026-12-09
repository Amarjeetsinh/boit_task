-- Conversational Analyst MySQL Schema
-- Tables: branch, customer_information, customer_onboarding, transaction (with foreign keys)

CREATE DATABASE IF NOT EXISTS conversational_analyst
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE conversational_analyst;

-- 1. Branch dimension table
CREATE TABLE IF NOT EXISTS branch (
    branch_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    branch_code VARCHAR(16) NOT NULL,
    branch_name VARCHAR(120) NOT NULL,
    city VARCHAR(80) NOT NULL,
    region VARCHAR(60) NOT NULL,
    country VARCHAR(60) NOT NULL DEFAULT 'USA',
    manager_name VARCHAR(100) NOT NULL,
    opened_date DATE NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (branch_id),
    UNIQUE KEY uq_branch_code (branch_code),
    KEY idx_branch_region (region),
    KEY idx_branch_city (city)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Customer information & onboarding applications table
CREATE TABLE IF NOT EXISTS customer_information (
    customer_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    branch_id INT UNSIGNED NOT NULL,
    customer_code VARCHAR(24) NOT NULL,
    customer_name VARCHAR(150) NOT NULL,
    customer_segment ENUM('Retail', 'SME', 'Corporate') NOT NULL,
    onboarding_status ENUM('Approved', 'Rejected', 'Pending', 'Under Review') NOT NULL,
    application_date DATE NOT NULL,
    onboarding_date DATE NULL,
    rejection_reason VARCHAR(200) NULL,
    risk_rating ENUM('Low', 'Medium', 'High') NOT NULL DEFAULT 'Low',
    kyc_verified BOOLEAN NOT NULL DEFAULT FALSE,
    monthly_income_usd DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    email VARCHAR(160) NOT NULL,
    phone VARCHAR(40) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (customer_id),
    UNIQUE KEY uq_customer_code (customer_code),
    KEY idx_customer_branch (branch_id),
    KEY idx_customer_segment (customer_segment),
    KEY idx_customer_status (onboarding_status),
    KEY idx_customer_app_date (application_date),
    CONSTRAINT fk_customer_branch
        FOREIGN KEY (branch_id)
        REFERENCES branch (branch_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Customer onboarding applications workflow table (FKs -> customer_information, branch)
CREATE TABLE IF NOT EXISTS customer_onboarding (
    onboarding_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    customer_id INT UNSIGNED NOT NULL,
    branch_id INT UNSIGNED NOT NULL,
    application_code VARCHAR(32) NOT NULL,
    customer_segment ENUM('Retail', 'SME', 'Corporate') NOT NULL,
    onboarding_status ENUM('Approved', 'Rejected', 'Pending', 'Under Review') NOT NULL,
    onboarding_channel ENUM('Branch', 'Digital', 'Partner', 'Relationship Manager') NOT NULL DEFAULT 'Digital',
    kyc_stage ENUM('Submitted', 'KYC Verified', 'Compliance Review', 'Completed', 'Declined') NOT NULL,
    application_date DATE NOT NULL,
    decision_date DATE NULL,
    processing_days INT UNSIGNED NULL,
    rejection_reason VARCHAR(200) NULL,
    assigned_officer VARCHAR(100) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (onboarding_id),
    UNIQUE KEY uq_onboarding_app_code (application_code),
    KEY idx_onb_customer (customer_id),
    KEY idx_onb_branch (branch_id),
    KEY idx_onb_segment (customer_segment),
    KEY idx_onb_status (onboarding_status),
    KEY idx_onb_app_date (application_date),
    KEY idx_onb_channel (onboarding_channel),
    CONSTRAINT fk_onboarding_customer
        FOREIGN KEY (customer_id)
        REFERENCES customer_information (customer_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_onboarding_branch
        FOREIGN KEY (branch_id)
        REFERENCES branch (branch_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Customer transactions table (`transaction` is quoted because TRANSACTION is a SQL keyword)
CREATE TABLE IF NOT EXISTS `transaction` (
    transaction_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    customer_id INT UNSIGNED NOT NULL,
    branch_id INT UNSIGNED NOT NULL,
    reference_code VARCHAR(32) NOT NULL,
    transaction_date DATETIME NOT NULL,
    transaction_type ENUM('Deposit', 'Withdrawal', 'Transfer', 'Payment', 'Loan Disbursement', 'FX') NOT NULL,
    amount DECIMAL(15, 2) NOT NULL,
    currency CHAR(3) NOT NULL DEFAULT 'USD',
    channel ENUM('Mobile', 'Web', 'Branch', 'ATM') NOT NULL,
    status ENUM('Completed', 'Pending', 'Failed', 'Reversed') NOT NULL DEFAULT 'Completed',
    description VARCHAR(255) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (transaction_id),
    UNIQUE KEY uq_transaction_ref (reference_code),
    KEY idx_tx_customer (customer_id),
    KEY idx_tx_branch (branch_id),
    KEY idx_tx_date (transaction_date),
    KEY idx_tx_status (status),
    KEY idx_tx_type (transaction_type),
    CONSTRAINT fk_tx_customer
        FOREIGN KEY (customer_id)
        REFERENCES customer_information (customer_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT fk_tx_branch
        FOREIGN KEY (branch_id)
        REFERENCES branch (branch_id)
        ON UPDATE CASCADE
        ON DELETE RESTRICT,
    CONSTRAINT chk_tx_amount_positive CHECK (amount > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Read-only database user for Conversational Analyst runtime queries (Guardrail Layer)
-- Update the password in production before running!
CREATE USER IF NOT EXISTS 'analyst_readonly'@'%' IDENTIFIED BY 'AnalystReadOnly_2026!';
CREATE USER IF NOT EXISTS 'analyst_readonly'@'localhost' IDENTIFIED BY 'AnalystReadOnly_2026!';

GRANT SELECT ON conversational_analyst.branch TO 'analyst_readonly'@'%';
GRANT SELECT ON conversational_analyst.customer_information TO 'analyst_readonly'@'%';
GRANT SELECT ON conversational_analyst.customer_onboarding TO 'analyst_readonly'@'%';
GRANT SELECT ON conversational_analyst.`transaction` TO 'analyst_readonly'@'%';

GRANT SELECT ON conversational_analyst.branch TO 'analyst_readonly'@'localhost';
GRANT SELECT ON conversational_analyst.customer_information TO 'analyst_readonly'@'localhost';
GRANT SELECT ON conversational_analyst.customer_onboarding TO 'analyst_readonly'@'localhost';
GRANT SELECT ON conversational_analyst.`transaction` TO 'analyst_readonly'@'localhost';

FLUSH PRIVILEGES;
