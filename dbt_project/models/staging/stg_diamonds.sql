SELECT
    CAST(carat AS DOUBLE) AS carat,
    cut,
    color,
    clarity,
    CAST(depth AS DOUBLE) AS depth_pct,
    CAST("table" AS DOUBLE) AS table_pct,
    CAST(price AS DOUBLE) AS price_usd
FROM {{ ref('diamonds') }}
WHERE price > 0
  AND carat > 0
