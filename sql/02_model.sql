-- One row per DELIVERED order with refunds and unit costs.
CREATE OR REPLACE TABLE orders AS
WITH b AS (
  SELECT c.order_id, c.customer_id, c.store_id, c.city, c.created_ist, c.gmv, c.discount, c.delivery_fee,
    c.promo_code, c.promised_minutes, c.delivered_minutes,
    hour(c.created_ist) AS hr,
    CASE WHEN hour(c.created_ist) < 4 THEN 'night' ELSE 'day' END AS daypart,
    CASE WHEN hour(c.created_ist) < 4 THEN '00-04 Night' WHEN hour(c.created_ist) < 12 THEN '04-12 Morning'
         WHEN hour(c.created_ist) < 17 THEN '12-17 Afternoon' WHEN hour(c.created_ist) < 22 THEN '17-22 Evening'
         ELSE '22-24 Late' END AS hour_band,
    c.created_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    CAST(date_trunc('week', c.created_ist) AS DATE) AS week_start,
    COALESCE(r.refund_amt,0) AS refund_amt, e.experiment_group
  FROM clean c
  LEFT JOIN refunds r USING (order_id)
  LEFT JOIN experiment e USING (customer_id)
  WHERE c.status='DELIVERED'),
sn AS (  -- night orders per store-night
  SELECT store_id, CAST(created_ist AS DATE) d, count(*) n FROM b WHERE daypart='night' AND since_launch GROUP BY 1,2)
SELECT b.*,
  CAST(0.22*(b.gmv-b.discount) + b.delivery_fee AS DOUBLE) AS net_revenue,
  CAST(rc.rider_cost_per_order AS DOUBLE) AS rider_cost,
  CAST(7.0 AS DOUBLE) AS packaging_cost,
  -- store-night cost spread over that store-night's orders (night only)
  CASE WHEN b.daypart='night' AND b.since_launch THEN CAST(2300 AS DOUBLE)/sn.n ELSE CAST(0 AS DOUBLE) END AS store_cost
FROM b
JOIN rider_cost rc ON rc.hour=b.hr
LEFT JOIN sn ON sn.store_id=b.store_id AND sn.d=CAST(b.created_ist AS DATE);

-- Every night-enabled store x every night since launch, including empty ones.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.d AS DATE) night_date, CAST(2300 AS DOUBLE) AS cost,
  (SELECT count(*) FROM orders o WHERE o.store_id=s.store_id AND o.daypart='night'
     AND CAST(o.created_ist AS DATE)=CAST(d.d AS DATE)) AS n_orders
FROM stores s, range(TIMESTAMP '2026-09-28', (SELECT CAST(max(created_ist) AS DATE)+1 FROM orders)::TIMESTAMP, INTERVAL 1 DAY) d(d)
WHERE s.night_enabled;
