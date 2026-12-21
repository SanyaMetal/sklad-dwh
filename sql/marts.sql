CREATE OR REPLACE TABLE mart_turnover
ENGINE = MergeTree ORDER BY (warehouse_id, product_id, day) AS
SELECT day, warehouse_id, product_id,
       sumIf(qty, kind = 'IN') AS received,
       sumIf(qty, kind = 'OUT') AS shipped,
       sumIf(qty, kind = 'MOVE' AND dst = warehouse_id) AS moved_in,
       sumIf(qty, kind = 'MOVE' AND src = warehouse_id) AS moved_out,
       sumIf(amount, kind != 'MOVE') AS turnover,
       round(toFloat64(turnover) / nullIf(received + shipped, 0), 2) AS avg_price,
       count() AS operations
FROM fact_movement
ARRAY JOIN [src, dst] AS warehouse_id
WHERE warehouse_id != 0
GROUP BY day, warehouse_id, product_id;

CREATE OR REPLACE TABLE mart_stock
ENGINE = MergeTree ORDER BY (warehouse_id, product_id, day) AS
WITH (SELECT max(day) FROM mart_turnover) AS last_day,
calendar AS (
    SELECT warehouse_id, product_id, addDays(first_day, offset_day) AS day
    FROM (
        SELECT warehouse_id, product_id, min(day) AS first_day
        FROM mart_turnover GROUP BY warehouse_id, product_id
    )
    ARRAY JOIN range(toUInt32(dateDiff('day', first_day, last_day) + 1)) AS offset_day
)
SELECT warehouse_id, product_id, day, shipped,
       sum(received + moved_in - shipped - moved_out) OVER (
           PARTITION BY warehouse_id, product_id ORDER BY day
           ROWS UNBOUNDED PRECEDING
       ) AS balance
FROM calendar LEFT JOIN mart_turnover USING (warehouse_id, product_id, day);
