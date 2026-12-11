SELECT
    "Order ID" AS order_id,
    CAST("Order Date" AS DATE) AS order_date,
    COALESCE(NULLIF(TRIM(Segment), ''), 'Unknown') AS segment,
    COALESCE(NULLIF(TRIM(Region), ''), 'Unknown') AS region,
    COALESCE(NULLIF(TRIM(Category), ''), 'Unknown') AS category,
    CAST(Sales AS DOUBLE) AS sales_usd,
    CAST(Quantity AS INTEGER) AS quantity,
    CAST(Discount AS DOUBLE) AS discount_rate,
    CAST(Profit AS DOUBLE) AS profit_usd
FROM read_csv_auto('{{ invocation_args_dict.get("project_dir", ".") }}/data/superstore_orders.csv', header=true)
WHERE "Order ID" IS NOT NULL
  AND Sales IS NOT NULL
  AND Sales > 0
