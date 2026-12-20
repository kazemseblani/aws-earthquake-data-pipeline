"""Glue PySpark job: clean raw USGS GeoJSON into Parquet partitioned by event date."""

import argparse
import logging

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
DEFAULT_INPUT = "data/raw/usgs_earthquakes"
DEFAULT_OUTPUT = "data/curated/earthquakes"
PARTITION_COLUMN = "event_date"

logger = logging.getLogger(__name__)


def read_raw(spark: SparkSession, path: str) -> DataFrame:
    """Read every raw daily file (dt=YYYY-MM-DD/events.json) under the input path."""
    return spark.read.option("multiLine", True).json(f"{path.rstrip('/')}/dt=*/events.json")


def transform(raw: DataFrame) -> DataFrame:
    """Flatten GeoJSON features, drop invalid rows, keep the latest version of each event."""
    events = raw.select(F.explode("features").alias("f")).select(
        F.col("f.id").alias("event_id"),
        F.col("f.properties.mag").cast("double").alias("magnitude"),
        F.col("f.properties.magType").alias("magnitude_type"),
        F.col("f.properties.place").alias("place"),
        (F.col("f.properties.time") / 1000).cast("timestamp").alias("event_time"),
        (F.col("f.properties.updated") / 1000).cast("timestamp").alias("updated_time"),
        F.col("f.properties.sig").cast("int").alias("significance"),
        F.col("f.properties.tsunami").cast("int").alias("tsunami_flag"),
        F.col("f.properties.status").alias("review_status"),
        F.col("f.properties.type").alias("event_type"),
        F.col("f.geometry.coordinates")[0].cast("double").alias("longitude"),
        F.col("f.geometry.coordinates")[1].cast("double").alias("latitude"),
        F.col("f.geometry.coordinates")[2].cast("double").alias("depth_km"),
    )

    valid = events.filter(
        F.col("event_id").isNotNull()
        & F.col("event_time").isNotNull()
        & F.col("magnitude").isNotNull()
        & (F.col("event_type") == "earthquake")
        & F.col("latitude").between(-90, 90)
        & F.col("longitude").between(-180, 180)
    )

    latest_first = Window.partitionBy("event_id").orderBy(F.col("updated_time").desc())
    deduped = (
        valid.withColumn("rn", F.row_number().over(latest_first))
        .filter(F.col("rn") == 1)
        .drop("rn")
    )

    region = F.regexp_extract("place", r" of (.+)$", 1)
    return deduped.withColumn(
        "region", F.when(region == "", F.col("place")).otherwise(region)
    ).withColumn(PARTITION_COLUMN, F.to_date("event_time"))


def write_curated(df: DataFrame, path: str) -> None:
    (
        df.write.mode("overwrite")
        .partitionBy(PARTITION_COLUMN)
        .parquet(path)
    )


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=DEFAULT_INPUT)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    # Glue adds its own arguments (--JOB_NAME, ...), so ignore unknown ones.
    args, _ = parser.parse_known_args(argv)
    return args


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO)
    args = parse_args(argv)
    spark = (
        SparkSession.builder.appName("usgs-earthquakes-transform")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS")
        .config("spark.hadoop.mapreduce.fileoutputcommitter.marksuccessfuljobs", "false")
        .getOrCreate()
    )
    curated = transform(read_raw(spark, args.input))
    write_curated(curated, args.output)
    logger.info("Wrote curated data to %s", args.output)


if __name__ == "__main__":
    main()