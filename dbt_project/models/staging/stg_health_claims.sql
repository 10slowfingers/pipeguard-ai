SELECT
    CAST(age AS INTEGER) AS patient_age,
    sex,
    CAST(bmi AS DOUBLE) AS bmi,
    CAST(children AS INTEGER) AS dependents_count,
    CASE WHEN smoker = 'yes' THEN 1 ELSE 0 END AS is_smoker,
    region,
    CAST(charges AS DOUBLE) AS claim_charges_usd
FROM {{ ref('health_claims') }}
WHERE charges > 0
  AND region IS NOT NULL
