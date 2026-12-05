SELECT
    o.customer_id,
    COUNT(*) AS order_count,
    SUM(o.gross_amount_usd) AS total_spend_usd,
    MAX(o.gross_amount_usd) AS max_single_order_usd
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1
