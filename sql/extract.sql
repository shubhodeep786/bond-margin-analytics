-- Every filter is a bound parameter and none is optional.
SELECT id, trade_date, entity, transaction_type, asset_owner, duration, asset_yield
FROM transactions
WHERE trade_date BETWEEN %(start)s AND %(end)s
  AND entity = %(entity)s
  AND transaction_type = %(transaction_type)s
  AND asset_owner = %(asset_owner)s
ORDER BY id
