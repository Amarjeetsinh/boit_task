-- Seed data for Conversational Analyst (MySQL)
USE conversational_analyst;

SET FOREIGN_KEY_CHECKS = 0;
TRUNCATE TABLE `transaction`;
TRUNCATE TABLE customer_onboarding;
TRUNCATE TABLE customer_information;
TRUNCATE TABLE branch;
SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- DATASET 1: CUSTOMER AND BRANCH INFORMATION (branch + customer_information)
-- ============================================================================
-- 1A. Branches (8 branches across US regions)
INSERT INTO branch (branch_id, branch_code, branch_name, city, region, country, manager_name, opened_date, is_active) VALUES
(1, 'BR-NYC-01', 'Manhattan Downtown', 'New York', 'Northeast', 'USA', 'Elena Rostova', '2018-03-15', TRUE),
(2, 'BR-SFO-02', 'San Francisco Market St', 'San Francisco', 'West', 'USA', 'Marcus Vance', '2019-07-01', TRUE),
(3, 'BR-CHI-03', 'Chicago Loop', 'Chicago', 'Midwest', 'USA', 'Priya Nair', '2017-11-20', TRUE),
(4, 'BR-AUS-04', 'Austin Tech Hub', 'Austin', 'South', 'USA', 'Daniel Brooks', '2021-02-10', TRUE),
(5, 'BR-MIA-05', 'Miami Brickell', 'Miami', 'Southeast', 'USA', 'Sofia Alvarez', '2020-06-18', TRUE),
(6, 'BR-SEA-06', 'Seattle Pike Place', 'Seattle', 'Northwest', 'USA', 'Liam OConnor', '2022-01-12', TRUE),
(7, 'BR-BOS-07', 'Boston Back Bay', 'Boston', 'Northeast', 'USA', 'Hannah Kim', '2019-09-05', TRUE),
(8, 'BR-DEN-08', 'Denver Union Station', 'Denver', 'Mountain', 'USA', 'Carlos Mendez', '2023-04-22', TRUE);

-- 1B. Customer Information (64 customers across Retail, SME, and Corporate segments, 2026-06 to 2026-12)
-- Designed with varied rejection rates across branches (Miami & Chicago higher, NYC & SFO lower)
-- and varied Retail vs SME vs Corporate volumes by month.
INSERT INTO customer_information (
    customer_id, branch_id, customer_code, customer_name, customer_segment,
    onboarding_status, application_date, onboarding_date, rejection_reason,
    risk_rating, kyc_verified, monthly_income_usd, email, phone
) VALUES
-- June 2026
(1,  1, 'CUST-1001', 'Apex Horizon Logistics LLC',   'SME',       'Approved',     '2026-06-04', '2026-06-09', NULL,                          'Low',    TRUE,  95000.00,  'finance@apexhorizon.com',    '+1-212-555-0101'),
(2,  1, 'CUST-1002', 'Clara Chen',                   'Retail',    'Approved',     '2026-06-07', '2026-06-10', NULL,                          'Low',    TRUE,  11200.00,  'clara.chen@example.com',     '+1-212-555-0102'),
(3,  3, 'CUST-1003', 'Midwest Steel Fabricators',    'SME',       'Rejected',     '2026-06-11', NULL,         'Incomplete Beneficial Owner', 'High',   FALSE, 64000.00,  'ops@midweststeel.com',       '+1-312-555-0103'),
(4,  5, 'CUST-1004', 'Mateo Silva',                  'Retail',    'Rejected',     '2026-06-14', NULL,         'Identity Verification Failed','High',   FALSE, 4200.00,   'mateo.silva@example.com',    '+1-305-555-0104'),
(5,  2, 'CUST-1005', 'Pacific BioLabs Inc',          'Corporate', 'Approved',     '2026-06-16', '2026-06-22', NULL,                          'Low',    TRUE,  420000.00, 'treasury@pacificbiolabs.io', '+1-415-555-0105'),
(6,  4, 'CUST-1006', 'LoneStar Cloud Systems',       'SME',       'Approved',     '2026-06-19', '2026-06-24', NULL,                          'Medium', TRUE,  78000.00,  'billing@lonestarcloud.io',   '+1-512-555-0106'),
(7,  5, 'CUST-1007', 'Coral Gables Imports',         'SME',       'Rejected',     '2026-06-22', NULL,         'Sanctions Screening Alert',   'High',   FALSE, 51000.00,  'compliance@cgimports.com',   '+1-305-555-0107'),
(8,  6, 'CUST-1008', 'Nora Lindqvist',               'Retail',    'Approved',     '2026-06-26', '2026-06-29', NULL,                          'Low',    TRUE,  9400.00,   'nora.l@example.com',         '+1-206-555-0108'),

-- July 2026
(9,  1, 'CUST-1009', 'Aurelia Capital Partners',     'Corporate', 'Approved',     '2026-07-02', '2026-07-08', NULL,                          'Low',    TRUE,  680000.00, 'cfo@aureliacapital.com',     '+1-212-555-0109'),
(10, 2, 'CUST-1010', 'Ethan Wright',                 'Retail',    'Approved',     '2026-07-05', '2026-07-08', NULL,                          'Low',    TRUE,  14500.00,  'ethan.wright@example.com',   '+1-415-555-0110'),
(11, 3, 'CUST-1011', 'Great Lakes Freight Co',       'SME',       'Rejected',     '2026-07-09', NULL,         'Insufficient Tax Filings',    'Medium', FALSE, 47000.00,  'ar@glfreight.com',           '+1-312-555-0111'),
(12, 3, 'CUST-1012', 'Olivia Harper',                'Retail',    'Approved',     '2026-07-12', '2026-07-15', NULL,                          'Low',    TRUE,  7800.00,   'olivia.h@example.com',       '+1-312-555-0112'),
(13, 4, 'CUST-1013', 'RedRiver Robotics',            'SME',       'Approved',     '2026-07-15', '2026-07-20', NULL,                          'Low',    TRUE,  112000.00, 'ap@redriverrobotics.com',    '+1-512-555-0113'),
(14, 5, 'CUST-1014', 'Biscayne Marine Services',     'SME',       'Rejected',     '2026-07-18', NULL,         'High Risk Jurisdiction',      'High',   FALSE, 58000.00,  'admin@biscaynemarine.com',   '+1-305-555-0114'),
(15, 7, 'CUST-1015', 'Samuel Osei',                  'Retail',    'Approved',     '2026-07-21', '2026-07-24', NULL,                          'Low',    TRUE,  10600.00,  'samuel.osei@example.com',    '+1-617-555-0115'),
(16, 8, 'CUST-1016', 'FrontRange Outfitters',        'SME',       'Rejected',     '2026-07-25', NULL,         'Expired Business License',    'Medium', FALSE, 32000.00,  'hello@frontrange.co',        '+1-303-555-0116'),
(17, 1, 'CUST-1017', 'Maya Patel',                   'Retail',    'Approved',     '2026-07-28', '2026-07-31', NULL,                          'Low',    TRUE,  13200.00,  'maya.patel@example.com',     '+1-212-555-0117'),

-- August 2026
(18, 2, 'CUST-1018', 'Vanguard Semiconductor Corp',  'Corporate', 'Approved',     '2026-08-03', '2026-08-10', NULL,                          'Low',    TRUE,  890000.00, 'treasury@vanguardsemi.com',  '+1-415-555-0118'),
(19, 4, 'CUST-1019', 'Zoe Martinez',                 'Retail',    'Approved',     '2026-08-06', '2026-08-09', NULL,                          'Low',    TRUE,  8900.00,   'zoe.m@example.com',          '+1-512-555-0119'),
(20, 5, 'CUST-1020', 'Tropical Sun Ventures',        'SME',       'Approved',     '2026-08-08', '2026-08-14', NULL,                          'Medium', TRUE,  61000.00,  'finance@tropicalsun.com',    '+1-305-555-0120'),
(21, 5, 'CUST-1021', 'Lucas Fernandez',              'Retail',    'Rejected',     '2026-08-11', NULL,         'Document Mismatch',           'High',   FALSE, 3800.00,   'lucas.f@example.com',        '+1-305-555-0121'),
(22, 6, 'CUST-1022', 'Cascade CleanTech LLC',        'SME',       'Approved',     '2026-08-14', '2026-08-19', NULL,                          'Low',    TRUE,  84000.00,  'accounts@cascadeclean.io',   '+1-206-555-0122'),
(23, 3, 'CUST-1023', 'Windy City Artisans',          'SME',       'Rejected',     '2026-08-17', NULL,         'Unverified Source of Funds',  'High',   FALSE, 29000.00,  'owner@windyartisans.com',    '+1-312-555-0123'),
(24, 7, 'CUST-1024', 'Beacon Hill Biotech',          'SME',       'Approved',     '2026-08-20', '2026-08-25', NULL,                          'Low',    TRUE,  135000.00, 'finance@beaconbiotech.com',  '+1-617-555-0124'),
(25, 8, 'CUST-1025', 'Chloe Bennett',                'Retail',    'Approved',     '2026-08-23', '2026-08-26', NULL,                          'Low',    TRUE,  9800.00,   'chloe.b@example.com',        '+1-303-555-0125'),
(26, 2, 'CUST-1026', 'BayArea Mobility Co',          'SME',       'Rejected',     '2026-08-27', NULL,         'Incomplete Beneficial Owner', 'Medium', FALSE, 44000.00,  'legal@bayareamobility.com',  '+1-415-555-0126'),

-- September 2026
(27, 1, 'CUST-1027', 'Hudson River Trading House',   'Corporate', 'Approved',     '2026-09-02', '2026-09-07', NULL,                          'Low',    TRUE,  750000.00, 'desk@hudsonhouse.com',       '+1-212-555-0127'),
(28, 1, 'CUST-1028', 'Liam Carter',                  'Retail',    'Approved',     '2026-09-05', '2026-09-08', NULL,                          'Low',    TRUE,  11900.00,  'liam.carter@example.com',    '+1-212-555-0128'),
(29, 3, 'CUST-1029', 'Noah Jenkins',                 'Retail',    'Approved',     '2026-09-09', '2026-09-12', NULL,                          'Low',    TRUE,  7200.00,   'noah.j@example.com',         '+1-312-555-0129'),
(30, 4, 'CUST-1030', 'Silicon Hills Analytics',      'SME',       'Approved',     '2026-09-11', '2026-09-16', NULL,                          'Low',    TRUE,  125000.00, 'finance@siliconhills.ai',    '+1-512-555-0130'),
(31, 5, 'CUST-1031', 'Miami Global Imports',         'SME',       'Rejected',     '2026-09-14', NULL,         'Sanctions Screening Alert',   'High',   FALSE, 73000.00,  'trade@miamiglobal.com',      '+1-305-555-0131'),
(32, 6, 'CUST-1032', 'Ava Johansson',                'Retail',    'Approved',     '2026-09-18', '2026-09-21', NULL,                          'Low',    TRUE,  10400.00,  'ava.j@example.com',          '+1-206-555-0132'),
(33, 7, 'CUST-1033', 'Charles River Ventures',       'Corporate', 'Approved',     '2026-09-20', '2026-09-26', NULL,                          'Low',    TRUE,  540000.00, 'ops@charlesrivervc.com',     '+1-617-555-0133'),
(34, 8, 'CUST-1034', 'Rocky Mountain Solar',         'SME',       'Approved',     '2026-09-24', '2026-09-29', NULL,                          'Medium', TRUE,  67000.00,  'ap@rockysolar.com',          '+1-303-555-0134'),
(35, 3, 'CUST-1035', 'Lakefront Hospitality Group',  'SME',       'Rejected',     '2026-09-27', NULL,         'Insufficient Tax Filings',    'Medium', FALSE, 38000.00,  'acct@lakefronthosp.com',     '+1-312-555-0135'),
(36, 2, 'CUST-1036', 'Sophia Nakamura',              'Retail',    'Approved',     '2026-09-29', '2026-10-02', NULL,                          'Low',    TRUE,  15600.00,  'sophia.n@example.com',       '+1-415-555-0136'),

-- October 2026
(37, 1, 'CUST-1037', 'Emerald Street Retail Group',  'SME',       'Approved',     '2026-10-03', '2026-10-08', NULL,                          'Low',    TRUE,  91000.00,  'finance@emeraldretail.com',  '+1-212-555-0137'),
(38, 2, 'CUST-1038', 'Golden Gate FinTech',          'SME',       'Approved',     '2026-10-06', '2026-10-11', NULL,                          'Low',    TRUE,  142000.00, 'treasury@ggfintech.io',      '+1-415-555-0138'),
(39, 4, 'CUST-1039', 'Travis County Builders',       'SME',       'Rejected',     '2026-10-09', NULL,         'Expired Business License',    'Medium', FALSE, 49000.00,  'billing@tcbuilders.com',     '+1-512-555-0139'),
(40, 5, 'CUST-1040', 'Isabella Torres',              'Retail',    'Rejected',     '2026-10-12', NULL,         'Identity Verification Failed','High',   FALSE, 4900.00,   'isabella.t@example.com',     '+1-305-555-0140'),
(41, 6, 'CUST-1041', 'Emerald Sound Systems',        'SME',       'Approved',     '2026-10-15', '2026-10-20', NULL,                          'Low',    TRUE,  76000.00,  'ops@emeraldsound.com',       '+1-206-555-0141'),
(42, 7, 'CUST-1042', 'Oliver Grant',                 'Retail',    'Approved',     '2026-10-18', '2026-10-21', NULL,                          'Low',    TRUE,  12100.00,  'oliver.g@example.com',       '+1-617-555-0142'),
(43, 8, 'CUST-1043', 'Mile High Logistics',          'SME',       'Rejected',     '2026-10-21', NULL,         'Unverified Source of Funds',  'High',   FALSE, 53000.00,  'dispatch@milehighlog.com',   '+1-303-555-0143'),
(44, 1, 'CUST-1044', 'Amelia Foster',                'Retail',    'Approved',     '2026-10-24', '2026-10-27', NULL,                          'Low',    TRUE,  10800.00,  'amelia.f@example.com',       '+1-212-555-0144'),
(45, 3, 'CUST-1045', 'Dearborn Packaging Corp',      'SME',       'Approved',     '2026-10-27', '2026-11-01', NULL,                          'Medium', TRUE,  88000.00,  'ap@dearbornpack.com',        '+1-312-555-0145'),
(46, 5, 'CUST-1046', 'Atlantic Freight Brokers',     'SME',       'Approved',     '2026-10-30', '2026-11-04', NULL,                          'Medium', TRUE,  79000.00,  'acct@atlanticfreight.com',   '+1-305-555-0146'),

-- November 2026
(47, 2, 'CUST-1047', 'Sierra Cloud Infrastructure',  'Corporate', 'Approved',     '2026-11-02', '2026-11-08', NULL,                          'Low',    TRUE,  610000.00, 'cfo@sierracloud.io',         '+1-415-555-0147'),
(48, 4, 'CUST-1048', 'Jackson Reed',                 'Retail',    'Approved',     '2026-11-05', '2026-11-08', NULL,                          'Low',    TRUE,  9100.00,   'jackson.r@example.com',      '+1-512-555-0148'),
(49, 6, 'CUST-1049', 'Puget Sound Marine',           'SME',       'Approved',     '2026-11-08', '2026-11-13', NULL,                          'Low',    TRUE,  103000.00, 'finance@pugetmarine.com',    '+1-206-555-0149'),
(50, 7, 'CUST-1050', 'Cambridge MedTech Labs',       'SME',       'Rejected',     '2026-11-11', NULL,         'Incomplete Beneficial Owner', 'Medium', FALSE, 69000.00,  'legal@cambridgemedtech.com', '+1-617-555-0150'),
(51, 8, 'CUST-1051', 'Harper Collinsworth',          'Retail',    'Approved',     '2026-11-14', '2026-11-17', NULL,                          'Low',    TRUE,  8400.00,   'harper.c@example.com',       '+1-303-555-0151'),
(52, 5, 'CUST-1052', 'South Beach Hospitality',      'SME',       'Rejected',     '2026-11-17', NULL,         'High Risk Jurisdiction',      'High',   FALSE, 46000.00,  'ops@southbeachhosp.com',     '+1-305-555-0152'),
(53, 1, 'CUST-1053', 'Benjamin Brooks',              'Retail',    'Approved',     '2026-11-19', '2026-11-22', NULL,                          'Low',    TRUE,  13900.00,  'ben.brooks@example.com',     '+1-212-555-0153'),
(54, 3, 'CUST-1054', 'Prairie Grain Exports',        'SME',       'Approved',     '2026-11-22', '2026-11-27', NULL,                          'Medium', TRUE,  118000.00, 'finance@prairiegrain.com',   '+1-312-555-0154'),
(55, 4, 'CUST-1055', 'Austin BioAnalytics',          'SME',       'Pending',      '2026-11-26', NULL,         NULL,                          'Low',    TRUE,  94000.00,  'ap@austinbio.io',            '+1-512-555-0155'),
(56, 2, 'CUST-1056', 'Evelyn Park',                  'Retail',    'Approved',     '2026-11-29', '2026-12-02', NULL,                          'Low',    TRUE,  16400.00,  'evelyn.park@example.com',    '+1-415-555-0156'),

-- December 2026
(57, 1, 'CUST-1057', 'Metro Energy Solutions',       'Corporate', 'Approved',     '2026-12-01', '2026-12-05', NULL,                          'Low',    TRUE,  520000.00, 'treasury@metroenergy.com',   '+1-212-555-0157'),
(58, 6, 'CUST-1058', 'Ryan Gallagher',               'Retail',    'Approved',     '2026-12-02', '2026-12-05', NULL,                          'Low',    TRUE,  11100.00,  'ryan.g@example.com',         '+1-206-555-0158'),
(59, 7, 'CUST-1059', 'New England Robotics',         'SME',       'Under Review', '2026-12-03', NULL,         NULL,                          'Medium', TRUE,  127000.00, 'finance@nerobotics.com',     '+1-617-555-0159'),
(60, 8, 'CUST-1060', 'Summit Alpine Gear',           'SME',       'Pending',      '2026-12-04', NULL,         NULL,                          'Low',    TRUE,  55000.00,  'acct@summitalpine.com',      '+1-303-555-0160'),
(61, 5, 'CUST-1061', 'Diego Morales',                'Retail',    'Rejected',     '2026-12-05', NULL,         'Document Mismatch',           'High',   FALSE, 5100.00,   'diego.m@example.com',        '+1-305-555-0161'),
(62, 3, 'CUST-1062', 'NorthShore Logistics',         'SME',       'Under Review', '2026-12-06', NULL,         NULL,                          'Medium', TRUE,  82000.00,  'ops@northshorelog.com',      '+1-312-555-0162'),
(63, 2, 'CUST-1063', 'Grace Lin',                    'Retail',    'Pending',      '2026-12-07', NULL,         NULL,                          'Low',    TRUE,  12800.00,  'grace.lin@example.com',      '+1-415-555-0163'),
(64, 4, 'CUST-1064', 'Capitol Hill Ventures',        'SME',       'Approved',     '2026-12-08', '2026-12-09', NULL,                          'Low',    TRUE,  148000.00, 'cfo@capitolhillvc.com',      '+1-512-555-0164');

-- ============================================================================
-- DATASET 2: ONBOARDING APPLICATIONS (customer_onboarding)
-- ============================================================================
-- 64 onboarding workflow records linked via FKs to customer_information & branch
INSERT INTO customer_onboarding (
    customer_id, branch_id, application_code, customer_segment, onboarding_status,
    onboarding_channel, kyc_stage, application_date, decision_date, processing_days,
    rejection_reason, assigned_officer
)
SELECT
    customer_id,
    branch_id,
    CONCAT('ONB-', LPAD(customer_id, 4, '0')),
    customer_segment,
    onboarding_status,
    CASE
        WHEN customer_segment = 'Corporate' THEN 'Relationship Manager'
        WHEN customer_id % 3 = 0 THEN 'Partner'
        WHEN customer_id % 2 = 0 THEN 'Digital'
        ELSE 'Branch'
    END,
    CASE onboarding_status
        WHEN 'Approved' THEN 'Completed'
        WHEN 'Rejected' THEN 'Declined'
        WHEN 'Under Review' THEN 'Compliance Review'
        ELSE CASE WHEN customer_id % 2 = 1 THEN 'Submitted' ELSE 'KYC Verified' END
    END,
    application_date,
    CASE
        WHEN onboarding_status = 'Approved' THEN onboarding_date
        WHEN onboarding_status = 'Rejected' THEN DATE_ADD(application_date, INTERVAL (2 + (customer_id % 5)) DAY)
        ELSE NULL
    END,
    CASE
        WHEN onboarding_status = 'Approved' THEN GREATEST(1, DATEDIFF(onboarding_date, application_date))
        WHEN onboarding_status = 'Rejected' THEN 2 + (customer_id % 5)
        ELSE GREATEST(1, DATEDIFF('2026-12-09', application_date))
    END,
    rejection_reason,
    CASE (customer_id % 4)
        WHEN 0 THEN 'A. Chen'
        WHEN 1 THEN 'R. Kapoor'
        WHEN 2 THEN 'M. Delgado'
        ELSE 'S. Lindholm'
    END
FROM customer_information
ORDER BY customer_id ASC;

-- ============================================================================
-- DATASET 3: TRANSACTIONS (`transaction`)
-- ============================================================================
-- 90 banking transactions linked via FKs to approved customers and branches
INSERT INTO `transaction` (
    customer_id, branch_id, reference_code, transaction_date, transaction_type,
    amount, currency, channel, status, description
) VALUES
-- Top Customer #1: Vanguard Semiconductor Corp (id=18, branch=2) -> Total Completed: 3,450,000.00
(18, 2, 'TX-2026-0001', '2026-08-15 10:12:00', 'Deposit',           1250000.00, 'USD', 'Web',    'Completed', 'Initial treasury funding'),
(18, 2, 'TX-2026-0002', '2026-09-10 14:30:00', 'Transfer',           950000.00, 'USD', 'Web',    'Completed', 'Equipment supplier settlement'),
(18, 2, 'TX-2026-0003', '2026-10-22 09:45:00', 'FX',                 750000.00, 'USD', 'Branch', 'Completed', 'EUR/USD hedging settlement'),
(18, 2, 'TX-2026-0004', '2026-11-18 16:05:00', 'Payment',            500000.00, 'USD', 'Web',    'Completed', 'Wafer fab milestone payment'),

-- Top Customer #2: Aurelia Capital Partners (id=9, branch=1) -> Total Completed: 2,820,000.00
(9,  1, 'TX-2026-0005', '2026-07-12 11:00:00', 'Deposit',           1100000.00, 'USD', 'Branch', 'Completed', 'Fund LP capital call deposit'),
(9,  1, 'TX-2026-0006', '2026-08-24 15:20:00', 'Transfer',           820000.00, 'USD', 'Web',    'Completed', 'Portfolio wire transfer'),
(9,  1, 'TX-2026-0007', '2026-10-05 13:10:00', 'Payment',            550000.00, 'USD', 'Web',    'Completed', 'Custodian settlement'),
(9,  1, 'TX-2026-0008', '2026-11-29 10:40:00', 'Deposit',            350000.00, 'USD', 'Web',    'Completed', 'Quarterly distribution inflow'),

-- Top Customer #3: Hudson River Trading House (id=27, branch=1) -> Total Completed: 2,340,000.00
(27, 1, 'TX-2026-0009', '2026-09-10 09:15:00', 'Deposit',            980000.00, 'USD', 'Web',    'Completed', 'Margin collateral deposit'),
(27, 1, 'TX-2026-0010', '2026-10-14 14:55:00', 'FX',                 760000.00, 'USD', 'Web',    'Completed', 'Cross-currency liquidity swap'),
(27, 1, 'TX-2026-0011', '2026-11-25 11:30:00', 'Transfer',           600000.00, 'USD', 'Branch', 'Completed', 'Clearing house settlement'),
(27, 1, 'TX-2026-0012', '2026-12-03 16:40:00', 'Transfer',           250000.00, 'USD', 'Web',    'Pending',   'Pending intraday settlement'),

-- Top Customer #4: Sierra Cloud Infrastructure (id=47, branch=2) -> Total Completed: 1,920,000.00
(47, 2, 'TX-2026-0013', '2026-11-10 10:05:00', 'Loan Disbursement',  850000.00, 'USD', 'Branch', 'Completed', 'Data center expansion facility'),
(47, 2, 'TX-2026-0014', '2026-11-21 12:45:00', 'Payment',            620000.00, 'USD', 'Web',    'Completed', 'GPU cluster procurement'),
(47, 2, 'TX-2026-0015', '2026-12-04 15:15:00', 'Deposit',            450000.00, 'USD', 'Web',    'Completed', 'Enterprise annual contract receipts'),

-- Top Customer #5: Pacific BioLabs Inc (id=5, branch=2) -> Total Completed: 1,590,000.00
(5,  2, 'TX-2026-0016', '2026-06-25 11:20:00', 'Deposit',            650000.00, 'USD', 'Web',    'Completed', 'Series B tranche deposit'),
(5,  2, 'TX-2026-0017', '2026-08-05 14:10:00', 'Payment',            490000.00, 'USD', 'Web',    'Completed', 'Clinical trial vendor payment'),
(5,  2, 'TX-2026-0018', '2026-10-18 09:50:00', 'Transfer',           450000.00, 'USD', 'Branch', 'Completed', 'Lab equipment lease payoff'),

-- Customer #6: Charles River Ventures (id=33, branch=7) -> Total Completed: 1,280,000.00
(33, 7, 'TX-2026-0019', '2026-09-28 10:30:00', 'Deposit',            700000.00, 'USD', 'Branch', 'Completed', 'Venture fund inflow'),
(33, 7, 'TX-2026-0020', '2026-11-04 13:20:00', 'Transfer',           580000.00, 'USD', 'Web',    'Completed', 'Portfolio Series A disbursement'),

-- Customer #7: Metro Energy Solutions (id=57, branch=1) -> Total Completed: 960,000.00
(57, 1, 'TX-2026-0021', '2026-12-06 09:00:00', 'Deposit',            560000.00, 'USD', 'Web',    'Completed', 'Grid project escrow deposit'),
(57, 1, 'TX-2026-0022', '2026-12-08 15:45:00', 'Payment',            400000.00, 'USD', 'Web',    'Completed', 'Turbine vendor wire'),

-- SME Customers
(1,  1, 'TX-2026-0023', '2026-06-15 10:15:00', 'Deposit',            185000.00, 'USD', 'Web',    'Completed', 'Freight receivables'),
(1,  1, 'TX-2026-0024', '2026-08-19 11:40:00', 'Payment',             92000.00, 'USD', 'Web',    'Completed', 'Fleet fuel & maintenance'),
(1,  1, 'TX-2026-0025', '2026-10-12 16:20:00', 'Transfer',           115000.00, 'USD', 'Mobile', 'Completed', 'Warehouse payroll funding'),

(6,  4, 'TX-2026-0026', '2026-07-03 09:30:00', 'Deposit',            140000.00, 'USD', 'Web',    'Completed', 'SaaS enterprise billing'),
(6,  4, 'TX-2026-0027', '2026-09-14 14:15:00', 'Payment',             68000.00, 'USD', 'Web',    'Completed', 'Cloud hosting invoice'),

(13, 4, 'TX-2026-0028', '2026-07-26 11:05:00', 'Loan Disbursement',  220000.00, 'USD', 'Branch', 'Completed', 'Robotics assembly line loan'),
(13, 4, 'TX-2026-0029', '2026-09-22 15:30:00', 'Payment',            110000.00, 'USD', 'Web',    'Completed', 'Component import settlement'),
(13, 4, 'TX-2026-0030', '2026-11-12 12:10:00', 'Deposit',            195000.00, 'USD', 'Web',    'Completed', 'OEM milestone invoice'),

(20, 5, 'TX-2026-0031', '2026-08-20 13:50:00', 'Deposit',            130000.00, 'USD', 'Branch', 'Completed', 'Wholesale receivables'),
(20, 5, 'TX-2026-0032', '2026-10-08 10:25:00', 'FX',                  84000.00, 'USD', 'Web',    'Completed', 'Supplier FX settlement'),

(22, 6, 'TX-2026-0033', '2026-08-25 09:45:00', 'Deposit',            165000.00, 'USD', 'Web',    'Completed', 'CleanTech grant disbursement'),
(22, 6, 'TX-2026-0034', '2026-10-30 16:00:00', 'Transfer',            98000.00, 'USD', 'Web',    'Completed', 'R&D contractor payment'),

(24, 7, 'TX-2026-0035', '2026-09-03 11:15:00', 'Deposit',            245000.00, 'USD', 'Web',    'Completed', 'Biotech licensing fee'),
(24, 7, 'TX-2026-0036', '2026-11-09 14:40:00', 'Payment',            128000.00, 'USD', 'Web',    'Completed', 'Reagent supply invoice'),

(30, 4, 'TX-2026-0037', '2026-09-20 10:00:00', 'Deposit',            210000.00, 'USD', 'Web',    'Completed', 'Analytics platform ARR'),
(30, 4, 'TX-2026-0038', '2026-11-15 15:25:00', 'Transfer',           105000.00, 'USD', 'Mobile', 'Completed', 'Bonus & tax reserve transfer'),

(34, 8, 'TX-2026-0039', '2026-10-04 09:35:00', 'Loan Disbursement',  175000.00, 'USD', 'Branch', 'Completed', 'Solar panel inventory financing'),
(34, 8, 'TX-2026-0040', '2026-11-28 13:15:00', 'Payment',             89000.00, 'USD', 'Web',    'Completed', 'Installation partner payout'),

(37, 1, 'TX-2026-0041', '2026-10-14 11:50:00', 'Deposit',            152000.00, 'USD', 'Branch', 'Completed', 'Store revenue sweep'),
(37, 1, 'TX-2026-0042', '2026-12-01 16:30:00', 'Payment',             74000.00, 'USD', 'Web',    'Completed', 'Holiday inventory restock'),

(38, 2, 'TX-2026-0043', '2026-10-19 10:20:00', 'Deposit',            290000.00, 'USD', 'Web',    'Completed', 'Platform settlement reserve'),
(38, 2, 'TX-2026-0044', '2026-11-24 14:05:00', 'Transfer',           160000.00, 'USD', 'Web',    'Completed', 'Partner bank sweep'),
(38, 2, 'TX-2026-0045', '2026-12-05 11:10:00', 'Transfer',            45000.00, 'USD', 'Web',    'Failed',    'Beneficiary account closed'),

(41, 6, 'TX-2026-0046', '2026-10-25 12:30:00', 'Deposit',            118000.00, 'USD', 'Web',    'Completed', 'Audio hardware receivables'),
(45, 3, 'TX-2026-0047', '2026-11-06 09:40:00', 'Deposit',            142000.00, 'USD', 'Branch', 'Completed', 'Packaging contract deposit'),
(46, 5, 'TX-2026-0048', '2026-11-11 15:00:00', 'FX',                 112000.00, 'USD', 'Web',    'Completed', 'LATAM carrier settlement'),
(49, 6, 'TX-2026-0049', '2026-11-18 10:55:00', 'Deposit',            198000.00, 'USD', 'Branch', 'Completed', 'Marine charter contract'),
(54, 3, 'TX-2026-0050', '2026-12-02 13:45:00', 'Deposit',            225000.00, 'USD', 'Web',    'Completed', 'Grain export letter of credit'),

-- Retail Customers
(2,  1, 'TX-2026-0051', '2026-06-18 09:15:00', 'Deposit',             12500.00, 'USD', 'Mobile', 'Completed', 'Salary direct deposit'),
(2,  1, 'TX-2026-0052', '2026-07-22 17:30:00', 'Payment',              3400.00, 'USD', 'Mobile', 'Completed', 'Rent & utilities payment'),
(2,  1, 'TX-2026-0053', '2026-09-15 12:10:00', 'Withdrawal',           1200.00, 'USD', 'ATM',    'Completed', 'ATM cash withdrawal'),

(8,  6, 'TX-2026-0054', '2026-07-04 10:20:00', 'Deposit',              9800.00, 'USD', 'Mobile', 'Completed', 'Payroll credit'),
(8,  6, 'TX-2026-0055', '2026-08-19 18:05:00', 'Payment',              2650.00, 'USD', 'Web',    'Completed', 'Online retail purchase'),

(10, 2, 'TX-2026-0056', '2026-07-14 11:45:00', 'Deposit',             18500.00, 'USD', 'Web',    'Completed', 'Brokerage transfer in'),
(10, 2, 'TX-2026-0057', '2026-09-28 14:20:00', 'Transfer',             7500.00, 'USD', 'Mobile', 'Completed', 'Family transfer'),

(12, 3, 'TX-2026-0058', '2026-07-20 08:50:00', 'Deposit',              6400.00, 'USD', 'Mobile', 'Completed', 'Monthly payroll'),
(12, 3, 'TX-2026-0059', '2026-10-03 16:15:00', 'Withdrawal',            800.00, 'USD', 'ATM',    'Completed', 'ATM withdrawal'),

(15, 7, 'TX-2026-0060', '2026-08-01 10:10:00', 'Deposit',             11200.00, 'USD', 'Mobile', 'Completed', 'Salary deposit'),
(15, 7, 'TX-2026-0061', '2026-10-15 13:35:00', 'Payment',              4100.00, 'USD', 'Web',    'Completed', 'Tuition installment'),

(17, 1, 'TX-2026-0062', '2026-08-07 09:25:00', 'Deposit',             15600.00, 'USD', 'Web',    'Completed', 'Consulting retainer'),
(17, 1, 'TX-2026-0063', '2026-11-02 15:40:00', 'Transfer',             5200.00, 'USD', 'Mobile', 'Reversed',  'Duplicate P2P transfer reversed'),

(19, 4, 'TX-2026-0064', '2026-08-18 11:00:00', 'Deposit',              8900.00, 'USD', 'Mobile', 'Completed', 'Direct deposit'),
(25, 8, 'TX-2026-0065', '2026-09-02 12:30:00', 'Deposit',             10400.00, 'USD', 'Mobile', 'Completed', 'Savings transfer in'),
(28, 1, 'TX-2026-0066', '2026-09-14 10:45:00', 'Deposit',             14200.00, 'USD', 'Web',    'Completed', 'Bonus deposit'),
(29, 3, 'TX-2026-0067', '2026-09-21 15:10:00', 'Payment',              2900.00, 'USD', 'Mobile', 'Completed', 'Mortgage payment'),
(32, 6, 'TX-2026-0068', '2026-09-29 09:05:00', 'Deposit',             11800.00, 'USD', 'Mobile', 'Completed', 'Salary credit'),
(36, 2, 'TX-2026-0069', '2026-10-09 14:50:00', 'Deposit',             22500.00, 'USD', 'Web',    'Completed', 'RSU sale proceeds'),
(42, 7, 'TX-2026-0070', '2026-10-27 11:20:00', 'Deposit',             13100.00, 'USD', 'Mobile', 'Completed', 'Payroll credit'),
(44, 1, 'TX-2026-0071', '2026-11-03 16:40:00', 'Payment',              4850.00, 'USD', 'Web',    'Completed', 'Travel booking'),
(48, 4, 'TX-2026-0072', '2026-11-14 10:15:00', 'Deposit',              9500.00, 'USD', 'Mobile', 'Completed', 'Salary deposit'),
(51, 8, 'TX-2026-0073', '2026-11-23 13:25:00', 'Withdrawal',           1500.00, 'USD', 'ATM',    'Completed', 'Cash withdrawal'),
(53, 1, 'TX-2026-0074', '2026-11-28 09:55:00', 'Deposit',             17200.00, 'USD', 'Mobile', 'Completed', 'Annual bonus credit'),
(56, 2, 'TX-2026-0075', '2026-12-05 12:00:00', 'Deposit',             19800.00, 'USD', 'Web',    'Completed', 'Investment transfer'),
(58, 6, 'TX-2026-0076', '2026-12-07 14:35:00', 'Payment',              3250.00, 'USD', 'Mobile', 'Completed', 'Utility & auto lease'),

-- Additional December & Multi-Channel Transactions across Branches
(64, 4, 'TX-2026-0077', '2026-12-09 10:10:00', 'Deposit',            240000.00, 'USD', 'Web',    'Completed', 'Venture fund initial capital'),
(45, 3, 'TX-2026-0078', '2026-11-20 14:15:00', 'Payment',             76500.00, 'USD', 'Web',    'Completed', 'Corrugated paper supplier invoice'),
(46, 5, 'TX-2026-0079', '2026-11-27 11:35:00', 'Transfer',            64000.00, 'USD', 'Branch', 'Completed', 'Port customs broker settlement'),
(49, 6, 'TX-2026-0080', '2026-12-01 09:40:00', 'Payment',             83000.00, 'USD', 'Web',    'Completed', 'Vessel dry-dock maintenance'),
(54, 3, 'TX-2026-0081', '2026-12-06 15:05:00', 'FX',                 118000.00, 'USD', 'Web',    'Completed', 'CAD/USD grain hedge settlement'),
(33, 7, 'TX-2026-0082', '2026-12-04 12:50:00', 'Payment',            145000.00, 'USD', 'Web',    'Completed', 'Legal & audit retainer'),
(28, 1, 'TX-2026-0083', '2026-10-18 17:10:00', 'Payment',              3950.00, 'USD', 'Mobile', 'Completed', 'Apartment lease autopay'),
(36, 2, 'TX-2026-0084', '2026-11-11 13:25:00', 'Transfer',             8200.00, 'USD', 'Mobile', 'Completed', 'Brokerage sweep'),
(42, 7, 'TX-2026-0085', '2026-11-19 16:00:00', 'Withdrawal',           1100.00, 'USD', 'ATM',    'Completed', 'ATM cash withdrawal'),
(25, 8, 'TX-2026-0086', '2026-10-22 10:30:00', 'Payment',              2850.00, 'USD', 'Web',    'Completed', 'Insurance annual premium'),
(19, 4, 'TX-2026-0087', '2026-11-08 09:20:00', 'Withdrawal',            950.00, 'USD', 'ATM',    'Completed', 'ATM withdrawal'),
(32, 6, 'TX-2026-0088', '2026-11-16 14:45:00', 'Payment',              3100.00, 'USD', 'Mobile', 'Completed', 'Healthcare deductible payment'),
(48, 4, 'TX-2026-0089', '2026-12-03 11:55:00', 'Transfer',             4200.00, 'USD', 'Mobile', 'Pending',   'Scheduled external ACH transfer'),
(51, 8, 'TX-2026-0090', '2026-12-06 16:20:00', 'Deposit',              8600.00, 'USD', 'Mobile', 'Completed', 'Year-end payroll credit');
