USE sklad;

CREATE TABLE dim_product (id Int32, name String, category LowCardinality(String))
ENGINE = MergeTree ORDER BY id;

CREATE TABLE dim_warehouse (id Int32, name String)
ENGINE = MergeTree ORDER BY id;

CREATE TABLE dim_supplier (id Int32, name String)
ENGINE = MergeTree ORDER BY id;

CREATE TABLE fact_movement (
    source_id Int64,
    document_id Int64,
    occurred_at DateTime('UTC'),
    day Date MATERIALIZED toDate(occurred_at),
    kind LowCardinality(String),
    supplier_id Int32,
    src Int32,
    dst Int32,
    product_id Int32,
    qty Int32,
    price Decimal(12,2),
    amount Decimal(18,2) MATERIALIZED qty * price
)
ENGINE = MergeTree
PARTITION BY toYYYYMM(day)
ORDER BY (day, product_id, source_id);
