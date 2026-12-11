SELECT
    region,
    category,
    COUNT(*) AS order_count,
    ROUND(SUM(sales_usd), 2) AS total_sales_usd,
    ROUND(SUM(profit_usd), 2) AS total_profit_usd,
    ROUND(AVG(profit_usd / NULLIF(sales_usd, 0)) * 100, 2) AS avg_margin_pct
FROM {{ ref('stg_superstore_orders') }}
GROUP BY 1, 2
