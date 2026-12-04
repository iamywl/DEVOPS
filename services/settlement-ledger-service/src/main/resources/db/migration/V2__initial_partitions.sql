-- previous month .. +12 months. The app keeps extending this window (PartitionMaintenance, daily).
SELECT ensure_ledger_partition((date_trunc('month', current_date) + (g * interval '1 month'))::date)
  FROM generate_series(-1, 12) AS g;
