SELECT
    CAST(id AS INTEGER) AS employee_id,
    first_name,
    last_name,
    COALESCE(NULLIF(TRIM(country), ''), 'Unknown') AS country,
    COALESCE(NULLIF(TRIM(gender), ''), 'Unspecified') AS gender,
    COALESCE(NULLIF(TRIM(title), ''), 'Unassigned') AS job_title,
    CAST(salary AS DOUBLE) AS annual_salary_usd
FROM read_parquet('{{ invocation_args_dict.get("project_dir", ".") }}/data/hr_employees.parquet')
WHERE id IS NOT NULL
  AND salary IS NOT NULL
  AND salary > 0
