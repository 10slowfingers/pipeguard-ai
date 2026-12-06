SELECT
    CAST("Title" AS VARCHAR) AS movie_title,
    COALESCE(NULLIF(TRIM("Major Genre"), ''), 'Uncategorized') AS genre,
    COALESCE(NULLIF(TRIM("Distributor"), ''), 'Independent') AS distributor,
    CAST("Production Budget" AS DOUBLE) AS production_budget_usd,
    CAST("Worldwide Gross" AS DOUBLE) AS worldwide_gross_usd,
    CAST("IMDB Rating" AS DOUBLE) AS imdb_rating
FROM read_json_auto('{{ invocation_args_dict.get("project_dir", ".") }}/data/box_office_movies.json')
WHERE "Worldwide Gross" IS NOT NULL
  AND "Worldwide Gross" > 0
