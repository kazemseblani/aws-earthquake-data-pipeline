-- Star schema: one fact table, two dimensions, one staging table.

CREATE TABLE IF NOT EXISTS dim_date (
    date_key        INT      NOT NULL,
    full_date       DATE     NOT NULL,
    calendar_year   SMALLINT NOT NULL,
    calendar_month  SMALLINT NOT NULL,
    calendar_day    SMALLINT NOT NULL,
    day_of_week     SMALLINT NOT NULL,
    is_weekend      BOOLEAN  NOT NULL,
    PRIMARY KEY (date_key)
) DISTSTYLE ALL;

CREATE TABLE IF NOT EXISTS dim_region (
    region_key  INT IDENTITY(1, 1),
    region      VARCHAR(256) NOT NULL,
    PRIMARY KEY (region_key)
) DISTSTYLE ALL;

CREATE TABLE IF NOT EXISTS fact_events (
    event_id        VARCHAR(64) NOT NULL,
    date_key        INT         NOT NULL,
    region_key      INT         NOT NULL,
    event_time      TIMESTAMP   NOT NULL,
    updated_time    TIMESTAMP,
    magnitude       DOUBLE PRECISION NOT NULL,
    magnitude_type  VARCHAR(16),
    depth_km        DOUBLE PRECISION,
    latitude        DOUBLE PRECISION NOT NULL,
    longitude       DOUBLE PRECISION NOT NULL,
    significance    INT,
    tsunami_flag    SMALLINT,
    review_status   VARCHAR(32),
    PRIMARY KEY (event_id)
) SORTKEY (event_time);

-- Column order must match the Parquet files written by glue_jobs/transform.py.
CREATE TABLE IF NOT EXISTS stg_events (
    event_id        VARCHAR(64),
    magnitude       DOUBLE PRECISION,
    magnitude_type  VARCHAR(16),
    place           VARCHAR(512),
    event_time      TIMESTAMP,
    updated_time    TIMESTAMP,
    significance    INT,
    tsunami_flag    INT,
    review_status   VARCHAR(32),
    event_type      VARCHAR(32),
    longitude       DOUBLE PRECISION,
    latitude        DOUBLE PRECISION,
    depth_km        DOUBLE PRECISION,
    region          VARCHAR(512)
);