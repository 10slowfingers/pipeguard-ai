SELECT
    CAST(order_id AS INTEGER) AS order_id,
    CAST(order_date AS DATE) AS order_date,
    region_id,
    customer_id,
    status,
    CAST(gross_amount_usd AS DOUBLE) AS gross_amount_usd
FROM {{ ref('raw_orders') }}
