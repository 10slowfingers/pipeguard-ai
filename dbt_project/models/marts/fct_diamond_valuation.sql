SELECT
    cut,
    clarity,
    COUNT(*) AS diamond_count,
    ROUND(AVG(carat), 3) AS avg_carat,
    ROUND(AVG(price_usd), 2) AS avg_price_usd,
    ROUND(SUM(price_usd), 2) AS total_valuation_usd
FROM {{ ref('stg_diamonds') }}
GROUP BY 1, 2
