SELECT
    pickup_borough,
    color,
    COUNT(*) AS trip_count,
    ROUND(SUM(fare), 2) AS total_fare_usd,
    ROUND(SUM(tip), 2) AS total_tip_usd,
    ROUND(SUM(total), 2) AS total_revenue_usd
FROM {{ ref('stg_nyc_taxis') }}
GROUP BY 1, 2
