-- Placeholders ${CURATED_PATH} and ${IAM_ROLE_ARN} are filled in by src/run_sql.py.

DELETE FROM stg_events;

COPY stg_events
FROM '${CURATED_PATH}'
IAM_ROLE '${IAM_ROLE_ARN}'
FORMAT AS PARQUET;

INSERT INTO dim_date
SELECT DISTINCT
    CAST(TO_CHAR(s.event_time, 'YYYYMMDD') AS INT),
    CAST(s.event_time AS DATE),
    DATE_PART(year, s.event_time),
    DATE_PART(month, s.event_time),
    DATE_PART(day, s.event_time),
    DATE_PART(dow, s.event_time),
    DATE_PART(dow, s.event_time) IN (0, 6)
FROM stg_events s
WHERE NOT EXISTS (
    SELECT 1 FROM dim_date d
    WHERE d.date_key = CAST(TO_CHAR(s.event_time, 'YYYYMMDD') AS INT)
);

INSERT INTO dim_region (region)
SELECT DISTINCT COALESCE(s.region, 'Unknown')
FROM stg_events s
WHERE NOT EXISTS (
    SELECT 1 FROM dim_region r WHERE r.region = COALESCE(s.region, 'Unknown')
);

DELETE FROM fact_events
WHERE event_id IN (SELECT event_id FROM stg_events);

INSERT INTO fact_events
SELECT
    s.event_id,
    CAST(TO_CHAR(s.event_time, 'YYYYMMDD') AS INT),
    r.region_key,
    s.event_time,
    s.updated_time,
    s.magnitude,
    s.magnitude_type,
    s.depth_km,
    s.latitude,
    s.longitude,
    s.significance,
    s.tsunami_flag,
    s.review_status
FROM stg_events s
JOIN dim_region r ON r.region = COALESCE(s.region, 'Unknown');