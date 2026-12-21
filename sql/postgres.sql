CREATE TABLE categories (
    id int PRIMARY KEY,
    name text NOT NULL,
    modified_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE products (
    id int PRIMARY KEY,
    name text NOT NULL,
    category_id int NOT NULL REFERENCES categories,
    modified_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE suppliers (
    id int PRIMARY KEY,
    name text NOT NULL,
    modified_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE warehouses (
    id int PRIMARY KEY,
    name text NOT NULL,
    modified_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id bigint PRIMARY KEY,
    occurred_at timestamp NOT NULL,
    kind text NOT NULL,
    supplier_id int REFERENCES suppliers,
    src int REFERENCES warehouses,
    dst int REFERENCES warehouses,
    modified_at timestamp NOT NULL DEFAULT now()
);

CREATE TABLE lines (
    id bigint PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents,
    product_id int NOT NULL REFERENCES products,
    qty int NOT NULL,
    price numeric(12,2) NOT NULL,
    modified_at timestamp NOT NULL DEFAULT now()
);
CREATE INDEX doc_changed ON documents(modified_at);
CREATE INDEX line_changed ON lines(modified_at);
CREATE INDEX line_doc ON lines(document_id, product_id, id);

CREATE TABLE stock (
    warehouse_id int REFERENCES warehouses,
    product_id int REFERENCES products,
    qty int NOT NULL,
    PRIMARY KEY (warehouse_id, product_id)
);

CREATE VIEW movements AS
SELECT l.id AS source_id, d.id AS document_id, d.occurred_at, d.kind,
       d.supplier_id, d.src, d.dst, l.product_id, l.qty, l.price,
       greatest(d.modified_at, l.modified_at) AS source_modified_at
FROM documents d JOIN lines l ON l.document_id = d.id;

CREATE FUNCTION mark_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.modified_at := now();
    RETURN NEW;
END $$;

DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['categories','products','suppliers','warehouses','documents','lines']
    LOOP
        EXECUTE format('CREATE TRIGGER mark BEFORE UPDATE ON %I
                         FOR EACH ROW EXECUTE FUNCTION mark_change()', t);
    END LOOP;
END $$;

CREATE SCHEMA etl;
CREATE TABLE etl.batches (
    batch_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at timestamp DEFAULT now(),
    finished_at timestamp,
    status text DEFAULT 'running',
    rows_read int DEFAULT 0,
    rows_loaded int DEFAULT 0,
    rows_rejected int DEFAULT 0,
    error_message text
);

CREATE TABLE etl.stage AS
SELECT m.*, 0::bigint AS batch_id, now()::timestamp AS extracted_at
FROM movements m WITH NO DATA;

CREATE TABLE etl.quarantine (LIKE etl.stage, reason text);
ALTER TABLE etl.quarantine ADD PRIMARY KEY (source_id);

CREATE TABLE etl.stg_product (id int, name text, category text);
CREATE TABLE etl.stg_supplier (id int, name text);
CREATE TABLE etl.stg_warehouse (id int, name text);

CREATE VIEW etl.accepted AS
SELECT s.* FROM etl.stage s
WHERE NOT EXISTS (SELECT 1 FROM etl.quarantine q WHERE q.source_id = s.source_id);

CREATE VIEW etl.valid_movements AS
SELECT m.* FROM movements m
WHERE NOT EXISTS (SELECT 1 FROM etl.quarantine q WHERE q.source_id = m.source_id);
