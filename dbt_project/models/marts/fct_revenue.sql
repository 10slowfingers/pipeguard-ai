SELECT
    o.order_date,
    o.region_id,
    SUM(o.gross_amount_usd) AS total_revenue
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1, 2
