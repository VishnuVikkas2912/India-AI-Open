-- Raw -> clean. Inputs: views raw_orders (all text), stores, experiment, rider_cost.
CREATE OR REPLACE TABLE stg AS
SELECT order_id, customer_id, store_id, rider_id, city AS city_raw, source_system, status,
  -- legacy_pos stamps UTC ('...Z'); app stamps IST. Convert BEFORE dedup and before any night flag.
  created_at LIKE '%Z' AS is_utc,
  CASE WHEN created_at LIKE '%Z'
       THEN CAST(replace(rtrim(created_at,'Z'),'T',' ') AS TIMESTAMP) + INTERVAL '330 minutes'
       ELSE CAST(created_at AS TIMESTAMP) END AS created_ist,
  CASE lower(trim(city))
    WHEN 'bombay' THEN 'Mumbai' WHEN 'mumbai' THEN 'Mumbai'
    WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
    WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram' THEN 'Gurugram'
    WHEN 'hyd' THEN 'Hyderabad' WHEN 'hyderabad' THEN 'Hyderabad' END AS city,
  CAST(gmv AS DOUBLE) gmv, CAST(discount AS DOUBLE) discount, CAST(delivery_fee AS DOUBLE) delivery_fee,
  promo_code, CAST(promised_minutes AS INT) promised_minutes,
  CAST(delivered_minutes AS DOUBLE) delivered_minutes, lower(is_test)='true' AS is_test
FROM raw_orders;

-- One row per order_id (copies are identical apart from city spelling / source system).
CREATE OR REPLACE TABLE dedup AS
SELECT * EXCLUDE rn FROM (
  SELECT *, row_number() OVER (PARTITION BY order_id ORDER BY source_system) rn FROM stg) WHERE rn=1;

CREATE OR REPLACE TABLE clean AS
SELECT * FROM dedup WHERE NOT is_test AND customer_id <> 'C_TEST_QA';

-- Refunds attach to the ORIGINAL order (and its timestamp). Refund ids are '<order_id>-R'.
CREATE OR REPLACE TABLE refunds AS
SELECT regexp_replace(order_id,'-R$','') AS order_id, created_ist AS refunded_ist, -gmv AS refund_amt
FROM clean WHERE status='REFUNDED';
