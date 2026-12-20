"""Ingest USGS earthquake events for one UTC day into raw storage (S3 or local files)."""

import argparse
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

try:  # optional: only needed for S3 uploads
    import boto3
except ImportError:
    boto3 = None

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
API_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
API_RECORD_LIMIT = 20_000  # hard limit per USGS query
REQUEST_TIMEOUT_SECONDS = 30
MAX_RETRIES = 4
BACKOFF_SECONDS = 2
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

S3_BUCKET = os.getenv("RAW_BUCKET")  # unset -> write locally
S3_PREFIX = "raw/usgs_earthquakes"
LOCAL_RAW_DIR = Path("data/raw/usgs_earthquakes")

logger = logging.getLogger(__name__)


def build_params(start: date, end: date) -> dict:
    """Query parameters for events in [start, end) (UTC)."""
    return {
        "format": "geojson",
        "starttime": start.isoformat(),
        "endtime": end.isoformat(),
        "orderby": "time-asc",
        "limit": API_RECORD_LIMIT,
    }


def fetch_events(start: date, end: date, session=None) -> dict:
    """Fetch events as GeoJSON, retrying on transient errors."""
    session = session or requests.Session()
    params = build_params(start, end)

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(API_URL, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        except (requests.ConnectionError, requests.Timeout) as exc:
            logger.warning("Attempt %d/%d failed: %s", attempt, MAX_RETRIES, exc)
        else:
            if response.status_code not in RETRYABLE_STATUS_CODES:
                response.raise_for_status()
                payload = response.json()
                if len(payload.get("features", [])) >= API_RECORD_LIMIT:
                    raise RuntimeError("Result hit the API limit; use a smaller window.")
                return payload
            logger.warning(
                "Attempt %d/%d got status %d", attempt, MAX_RETRIES, response.status_code
            )
        if attempt < MAX_RETRIES:
            time.sleep(BACKOFF_SECONDS * 2 ** (attempt - 1))

    raise RuntimeError(f"USGS API unavailable after {MAX_RETRIES} attempts")


def save_raw(payload: dict, day: date, bucket: str = None) -> str:
    """Write the raw payload to S3 when configured, otherwise to a local folder."""
    bucket = bucket or S3_BUCKET
    partition = f"dt={day.isoformat()}/events.json"
    body = json.dumps(payload).encode("utf-8")

    if bucket and boto3 is not None:
        key = f"{S3_PREFIX}/{partition}"
        boto3.client("s3").put_object(
            Bucket=bucket, Key=key, Body=body, ContentType="application/json"
        )
        return f"s3://{bucket}/{key}"

    if bucket:
        logger.warning("A bucket is set but boto3 is not installed; writing locally.")
    path = LOCAL_RAW_DIR / partition
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return str(path)


def ingest_day(day: date, bucket: str = None) -> str:
    payload = fetch_events(day, day + timedelta(days=1))
    location = save_raw(payload, day, bucket)
    logger.info("Saved %d events for %s to %s", len(payload["features"]), day, location)
    return location


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        help="UTC day to ingest (YYYY-MM-DD). Defaults to yesterday.",
    )
    parser.add_argument("--bucket", help="S3 bucket for raw files (default: RAW_BUCKET).")
    # Glue adds its own arguments, so ignore unknown ones.
    args, _ = parser.parse_known_args(argv)
    return args


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)
    day = args.date or datetime.now(timezone.utc).date() - timedelta(days=1)
    ingest_day(day, args.bucket)


if __name__ == "__main__":
    main()