from pathlib import Path

import pytest

pytest.importorskip("pyspark")  # skipped when PySpark isn't installed

from pyspark.sql import SparkSession  # noqa: E402

from glue_jobs.transform import transform  # noqa: E402

SAMPLE = Path(__file__).resolve().parent.parent / "sample_data" / "sample_events.json"


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[1]")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture(scope="module")
def result(spark):
    raw = spark.read.option("multiLine", True).json(str(SAMPLE))
    return transform(raw)


def test_invalid_and_non_earthquake_rows_are_dropped(result):
    assert sorted(r.event_id for r in result.collect()) == ["ev1", "ev4"]


def test_latest_version_of_duplicate_is_kept(result):
    row = result.filter("event_id = 'ev1'").collect()[0]
    assert row.magnitude == 4.6


def test_region_is_extracted_from_place(result):
    row = result.filter("event_id = 'ev4'").collect()[0]
    assert row.region == "Exampleville, Chile"