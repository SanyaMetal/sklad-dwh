SELECT p.name, count() AS operations, sum(f.qty) AS units
FROM fact_movement f JOIN dim_product p ON p.id = f.product_id
GROUP BY p.id, p.name ORDER BY operations DESC, p.id LIMIT 10;

SELECT p.name, sum(t.turnover) AS rubles
FROM dim_product p LEFT JOIN mart_turnover t ON t.product_id = p.id
GROUP BY p.id, p.name ORDER BY rubles, p.id LIMIT 10;

SELECT day, sum(received) AS receipts, sum(shipped) AS shipments,
       shipments - lagInFrame(toNullable(shipments)) OVER (ORDER BY day) AS delta
FROM mart_turnover GROUP BY day ORDER BY day DESC LIMIT 14;

SELECT toStartOfMonth(day) AS month, sum(shipped) AS units,
       round(units / uniqExact(day), 1) AS units_per_day
FROM mart_turnover GROUP BY month ORDER BY month;

SELECT kind, count() AS operations, round(avg(qty), 2) AS mean_qty
FROM fact_movement GROUP BY kind ORDER BY kind;

SELECT toStartOfMonth(day) AS month,
       round(toFloat64(sum(amount)) / sum(qty), 2) AS price_rub,
       round(price_rub - lagInFrame(toNullable(price_rub)) OVER (ORDER BY month), 2) AS change_rub
FROM fact_movement WHERE kind = 'IN' AND product_id = 1
GROUP BY month ORDER BY month;

SELECT s.name, uniqExact(f.document_id) AS deliveries,
       sum(f.qty) AS units, sum(f.amount) AS rubles
FROM fact_movement f JOIN dim_supplier s ON s.id = f.supplier_id
WHERE f.kind = 'IN' GROUP BY s.id, s.name ORDER BY rubles DESC;

SELECT max(day) AS as_of, w.name AS warehouse, argMax(balance, day) AS stock
FROM mart_stock m JOIN dim_warehouse w ON w.id = m.warehouse_id
WHERE product_id = 1 GROUP BY w.id, w.name, toStartOfMonth(day)
ORDER BY as_of DESC, warehouse;

WITH rate AS (
    SELECT day, warehouse_id, product_id, balance,
           avg(shipped) OVER (PARTITION BY warehouse_id, product_id
                              ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS daily
    FROM mart_stock
)
SELECT day, w.name AS warehouse, p.name AS product, balance,
       round(daily, 2) AS per_day, round(balance / daily, 1) AS days_left
FROM rate r JOIN dim_warehouse w ON w.id = r.warehouse_id
            JOIN dim_product p ON p.id = r.product_id
WHERE day = (SELECT max(day) FROM mart_stock) AND daily > 0 AND balance < 3 * daily
ORDER BY days_left, warehouse, product LIMIT 10;

WITH (SELECT max(day) FROM mart_turnover) AS last_day
SELECT w.name AS warehouse,
       sumIf(turnover, day > last_day - 30) AS current_rub,
       sumIf(turnover, day <= last_day - 30) AS previous_rub,
       current_rub - previous_rub AS delta_rub
FROM mart_turnover t JOIN dim_warehouse w ON w.id = t.warehouse_id
WHERE day > last_day - 60 GROUP BY w.id, w.name ORDER BY warehouse;
