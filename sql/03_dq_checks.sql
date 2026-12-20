SELECT 'fact_not_empty' AS check_name,
       CASE WHEN COUNT(*) = 0 THEN 1 ELSE 0 END AS failures
FROM fact_events;

SELECT 'duplicate_event_ids' AS check_name,
       COUNT(*) - COUNT(DISTINCT event_id) AS failures
FROM fact_events;

SELECT 'magnitude_out_of_range' AS check_name, COUNT(*) AS failures
FROM fact_events
WHERE magnitude < -2 OR magnitude > 10;

SELECT 'depth_out_of_range' AS check_name, COUNT(*) AS failures
FROM fact_events
WHERE depth_km < -10 OR depth_km > 800;

SELECT 'event_in_the_future' AS check_name, COUNT(*) AS failures
FROM fact_events
WHERE event_time > GETDATE();

SELECT 'orphan_date_keys' AS check_name, COUNT(*) AS failures
FROM fact_events f
LEFT JOIN dim_date d ON d.date_key = f.date_key
WHERE d.date_key IS NULL;

SELECT 'orphan_region_keys' AS check_name, COUNT(*) AS failures
FROM fact_events f
LEFT JOIN dim_region r ON r.region_key = f.region_key
WHERE r.region_key IS NULL;