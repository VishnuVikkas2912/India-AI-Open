# Answer table

## Q1. Delivered orders after cleaning (16 weeks)

```
 delivered_orders
           316981
```

```sql
SELECT count(*) AS delivered_orders FROM orders
```

## Q2. Net GMV by city since launch, ranked

```
     city         gmv   refunds     net_gmv  rnk
Bengaluru 32768928.70 645156.96 32123771.74    1
   Mumbai 29750190.00 586162.51 29164027.49    2
 Gurugram 17351666.92 334294.26 17017372.66    3
Hyderabad 17133019.82 317167.30 16815852.52    4
```

```sql
SELECT city, round(sum(gmv),2) AS gmv, round(sum(refund_amt),2) AS refunds,
  round(sum(gmv-refund_amt),2) AS net_gmv,
  rank() OVER (ORDER BY sum(gmv-refund_amt) DESC) AS rnk
FROM orders WHERE since_launch GROUP BY city ORDER BY rnk
```

## Q3. Night share of orders since launch (%)

```
 night_share_pct  night_orders  all_orders
           16.89         29343      173726
```

```sql
SELECT round(100.0*avg((daypart='night')::INT),2) AS night_share_pct,
  count(*) FILTER (WHERE daypart='night') AS night_orders, count(*) AS all_orders
FROM orders WHERE since_launch
```

## Q4. AOV (GMV) night and day since launch

```
daypart    aov
  night 475.08
    day 575.30
```

```sql
SELECT daypart, round(avg(gmv),2) AS aov FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC
```

## Q5. On-time % night and day since launch

```
daypart  on_time_pct
  night        80.31
    day        66.58
```

```sql
SELECT daypart, round(100.0*avg((delivered_minutes<=promised_minutes)::INT),2) AS on_time_pct
FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC
```

## Q6. Contribution margin per order, night and day since launch

```
daypart  cm_per_order
  night        -21.52
    day         97.17
```

```sql
WITH v AS (
  SELECT daypart, count(*) n, sum(net_revenue-rider_cost-packaging_cost) contrib
  FROM orders WHERE since_launch GROUP BY 1),
fixed AS (SELECT sum(cost) c FROM store_nights)
SELECT daypart, round((contrib - CASE WHEN daypart='night' THEN fixed.c ELSE 0 END)/n,2) AS cm_per_order
FROM v, fixed ORDER BY 1 DESC
```

## Q7. City with most negative CM per night order

```
     city  cm_per_night_order
Hyderabad              -52.14
 Gurugram              -50.65
   Mumbai               -9.41
Bengaluru               -1.77
```

```sql
WITH v AS (
  SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging_cost) contrib
  FROM orders WHERE since_launch AND daypart='night' GROUP BY 1),
f AS (SELECT city, sum(cost) c FROM store_nights GROUP BY 1)
SELECT city, round((contrib-c)/n,2) AS cm_per_night_order FROM v JOIN f USING(city) ORDER BY 2
```

## Q8. Night repeat rate (%)

```
 repeat_pct  repeaters  night_customers
      85.72       7687             8968
```

```sql
WITH c AS (
  SELECT customer_id, count(*) n FROM orders WHERE since_launch AND daypart='night' GROUP BY 1)
SELECT round(100.0*avg((n>=2)::INT),2) AS repeat_pct, count(*) FILTER (WHERE n>=2) AS repeaters, count(*) AS night_customers FROM c
```

## Q9. Refund rate (% of GMV) night and day since launch

```
daypart  refund_rate_pct
  night            2.719
    day            1.810
```

```sql
SELECT daypart, round(100.0*sum(refund_amt)/sum(gmv),3) AS refund_rate_pct
FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC
```

## Q10. Duplicate order rows removed

```
 duplicate_rows
           3702
```

```sql
SELECT (SELECT count(*) FROM stg) - (SELECT count(*) FROM dedup) AS duplicate_rows
```

## Q11. Raw rows stamped in UTC

```
 utc_rows
   102224
```

```sql
SELECT count(*) AS utc_rows FROM stg WHERE is_utc
```

## Q12. Night orders per assigned user, and lift

```
            g  users  night_orders  per_user  lift_pct
      control  20902         13589    0.6501      0.00
free_delivery  21098         15754    0.7467     14.85
```

```sql
WITH u AS (SELECT experiment_group g, count(*) users FROM experiment GROUP BY 1),
o AS (SELECT experiment_group g, count(*) n FROM orders WHERE since_launch AND daypart='night' GROUP BY 1),
r AS (SELECT g, users, n, n*1.0/users AS per_user FROM u JOIN o USING(g))
SELECT g, users, n AS night_orders, round(per_user,4) AS per_user,
  round(100*(per_user/(SELECT per_user FROM r WHERE g='control')-1),2) AS lift_pct
FROM r ORDER BY g
```
