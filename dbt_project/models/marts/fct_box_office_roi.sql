SELECT
    genre,
    COUNT(*) AS movie_count,
    ROUND(SUM(COALESCE(production_budget_usd, 0.0)), 2) AS total_budget_usd,
    ROUND(SUM(worldwide_gross_usd), 2) AS total_worldwide_gross_usd,
    ROUND(AVG(imdb_rating), 2) AS avg_imdb_rating
FROM {{ ref('stg_box_office_movies') }}
GROUP BY 1
