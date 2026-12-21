-- M2: margin build-up per order by hour band x city, since launch (day and night on the same window).
WITH v AS (
  SELECT city, hour_band, count(*) n, sum(gmv) gmv, sum(discount) disc, sum(delivery_fee) fee,
    sum(net_revenue) nr, sum(rider_cost) rider, sum(packaging_cost) pack, sum(refund_amt) refunds
  FROM orders WHERE since_launch GROUP BY GROUPING SETS ((city,hour_band),(hour_band))),
f AS (SELECT city, '00-04 Night' AS hour_band, sum(cost) store FROM store_nights
      GROUP BY GROUPING SETS ((city),()))
SELECT COALESCE(v.city,'All cities') AS city, v.hour_band, n AS orders,
  round(gmv/n,2) AS aov, round(disc/n,2) AS discount, round(0.22*(gmv-disc)/n,2) AS goods_margin,
  round(fee/n,2) AS delivery_fee, round(nr/n,2) AS net_revenue, round(rider/n,2) AS rider,
  round(pack/n,2) AS packaging, round(COALESCE(f.store,0)/n,2) AS store_cost,
  round((nr-rider-pack)/n,2) AS cm_before_store,
  round((nr-rider-pack-COALESCE(f.store,0))/n,2) AS cm_per_order,
  round(nr-rider-pack-COALESCE(f.store,0),0) AS cm_total,
  round((nr-rider-pack-COALESCE(f.store,0)-refunds)/n,2) AS cm_if_refunds_deducted
FROM v LEFT JOIN f ON f.hour_band=v.hour_band AND f.city IS NOT DISTINCT FROM v.city
ORDER BY city, hour_band;
