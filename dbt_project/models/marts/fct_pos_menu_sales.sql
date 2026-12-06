SELECT
    item_name,
    COUNT(*) AS order_lines,
    SUM(quantity) AS total_units_sold,
    ROUND(SUM(line_total_usd), 2) AS total_sales_usd
FROM {{ ref('stg_pos_orders') }}
GROUP BY 1
