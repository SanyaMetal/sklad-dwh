TRUNCATE etl.stage, etl.stg_product, etl.stg_supplier, etl.stg_warehouse;

INSERT INTO etl.stg_product
SELECT p.id, trim(p.name), trim(c.name)
FROM products p JOIN categories c ON c.id = p.category_id
WHERE greatest(p.modified_at, c.modified_at) > %(since)s;

INSERT INTO etl.stg_supplier
SELECT id, trim(name) FROM suppliers WHERE modified_at > %(since)s;

INSERT INTO etl.stg_warehouse
SELECT id, trim(name) FROM warehouses WHERE modified_at > %(since)s;

-- Учитываем изменения как позиции, так и шапки документа.
INSERT INTO etl.stage
WITH changed AS (
    SELECT id FROM lines WHERE modified_at > %(since)s
    UNION
    SELECT l.id FROM documents d JOIN lines l ON l.document_id = d.id
    WHERE d.modified_at > %(since)s
)
SELECT m.*, %(batch)s, now()
FROM changed c JOIN movements m ON m.source_id = c.id;
