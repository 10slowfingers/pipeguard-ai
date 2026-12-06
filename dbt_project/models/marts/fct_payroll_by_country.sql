SELECT
    country,
    COUNT(*) AS employee_count,
    ROUND(AVG(annual_salary_usd), 2) AS avg_salary_usd,
    ROUND(SUM(annual_salary_usd), 2) AS total_payroll_usd
FROM {{ ref('stg_hr_employees') }}
GROUP BY 1
