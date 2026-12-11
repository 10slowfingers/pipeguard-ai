SELECT
    segment,
    category,
    COUNT(*) AS line_items,
    ROUND(AVG(discount_rate) * 100, 2) AS avg_discount_pct,
    ROUND(SUM(profit_usd), 2) AS total_profit_usd
FROM {{ ref('stg_superstore_orders') }}
GROUP BY 1, 2
