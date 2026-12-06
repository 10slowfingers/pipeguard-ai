SELECT
    customerID AS customer_id,
    gender,
    CAST(SeniorCitizen AS INTEGER) AS is_senior,
    CAST(tenure AS INTEGER) AS tenure_months,
    Contract AS contract_type,
    PaymentMethod AS payment_method,
    CAST(MonthlyCharges AS DOUBLE) AS monthly_charges_usd,
    COALESCE(TRY_CAST(NULLIF(TRIM(CAST(TotalCharges AS VARCHAR)), '') AS DOUBLE), 0.0) AS total_charges_usd,
    CASE WHEN Churn = 'Yes' THEN 1 ELSE 0 END AS is_churned
FROM {{ ref('telco_churn') }}
WHERE customerID IS NOT NULL
