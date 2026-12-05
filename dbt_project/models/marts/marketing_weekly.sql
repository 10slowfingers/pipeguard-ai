SELECT
    event_week,
    channel,
    SUM(CAST(clicks AS INTEGER)) AS total_clicks,
    SUM(CAST(spend_usd AS DOUBLE)) AS total_spend_usd
FROM {{ ref('raw_marketing_events') }}
GROUP BY 1, 2
