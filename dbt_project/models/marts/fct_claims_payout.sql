SELECT
    region,
    is_smoker,
    COUNT(*) AS claim_count,
    ROUND(AVG(bmi), 2) AS avg_bmi,
    ROUND(AVG(claim_charges_usd), 2) AS avg_claim_usd,
    ROUND(SUM(claim_charges_usd), 2) AS total_payout_usd
FROM {{ ref('stg_health_claims') }}
GROUP BY 1, 2
