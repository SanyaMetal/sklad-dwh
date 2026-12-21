DELETE FROM etl.quarantine q USING etl.stage s WHERE q.source_id = s.source_id;

INSERT INTO etl.quarantine
WITH checked AS (
    SELECT s.*,
      CASE
        WHEN s.product_id IS NULL OR s.kind IS NULL OR s.qty IS NULL
          OR s.price IS NULL OR s.occurred_at IS NULL OR s.document_id IS NULL
          THEN 'Пропуск обязательного поля'
        WHEN s.qty <= 0 THEN 'Количество должно быть положительным'
        WHEN s.price <= 0 THEN 'Цена должна быть положительной'
        WHEN s.occurred_at < DATE '2025-01-01' OR s.occurred_at > now()
          THEN 'Дата вне периода работы склада'
        WHEN p.id IS NULL OR (s.supplier_id IS NOT NULL AND v.id IS NULL)
          OR (s.src IS NOT NULL AND a.id IS NULL) OR (s.dst IS NOT NULL AND b.id IS NULL)
          THEN 'Неизвестный товар, поставщик или склад'
        WHEN NOT (
            (s.kind = 'IN' AND s.src IS NULL AND s.dst IS NOT NULL AND s.supplier_id IS NOT NULL)
         OR (s.kind = 'OUT' AND s.src IS NOT NULL AND s.dst IS NULL AND s.supplier_id IS NULL)
         OR (s.kind = 'MOVE' AND s.src IS NOT NULL AND s.dst IS NOT NULL
             AND s.src <> s.dst AND s.supplier_id IS NULL)
        ) THEN 'Недопустимый маршрут или тип движения'
        WHEN EXISTS (SELECT 1 FROM lines l WHERE l.document_id = s.document_id
                     AND l.product_id = s.product_id AND l.id < s.source_id)
          THEN 'Повтор товара в документе'
      END AS reason
    FROM etl.stage s
    LEFT JOIN products p ON p.id = s.product_id
    LEFT JOIN suppliers v ON v.id = s.supplier_id
    LEFT JOIN warehouses a ON a.id = s.src
    LEFT JOIN warehouses b ON b.id = s.dst
)
SELECT * FROM checked WHERE reason IS NOT NULL;
