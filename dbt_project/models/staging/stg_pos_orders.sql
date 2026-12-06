SELECT
    CAST(order_id AS BIGINT) AS order_id,
    CAST(quantity AS INTEGER) AS quantity,
    TRIM(item_name) AS item_name,
    COALESCE(choice_description, 'Standard') AS choice_description,
    CAST(REPLACE(TRIM(item_price), '$', '') AS DOUBLE) AS line_total_usd
FROM read_csv_auto('{{ invocation_args_dict.get("project_dir", ".") }}/data/pos_orders.tsv', delim='\t')
WHERE order_id IS NOT NULL
  AND item_name IS NOT NULL
