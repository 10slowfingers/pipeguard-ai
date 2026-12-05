SELECT
    CAST(pickup AS TIMESTAMP) AS pickup_at,
    CAST(dropoff AS TIMESTAMP) AS dropoff_at,
    COALESCE(CAST(passengers AS INTEGER), 1) AS passengers,
    CAST(distance AS DOUBLE) AS distance_miles,
    CAST(fare AS DOUBLE) AS fare,
    CAST(tip AS DOUBLE) AS tip,
    CAST(tolls AS DOUBLE) AS tolls,
    CAST(total AS DOUBLE) AS total,
    color,
    COALESCE(payment, 'unknown') AS payment,
    pickup_borough,
    dropoff_borough
FROM {{ ref('nyc_taxis') }}
WHERE pickup_borough IS NOT NULL
  AND total >= 0
