SELECT
    contract_type,
    payment_method,
    COUNT(*) AS customer_count,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * SUM(is_churned) / COUNT(*), 2) AS churn_rate_pct,
    ROUND(SUM(monthly_charges_usd), 2) AS monthly_recurring_revenue_usd
FROM {{ ref('stg_telco_churn') }}
GROUP BY 1, 2
