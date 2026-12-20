"""Run the Redshift SQL files through the Redshift Data API."""

import argparse
import logging
import os
import time
from pathlib import Path

try:  # optional: only needed to talk to AWS
    import boto3
except ImportError:
    boto3 = None

# --------------------------------------------------------------------------- #
# Configuration
# --------------------------------------------------------------------------- #
WORKGROUP = os.getenv("REDSHIFT_WORKGROUP")
DATABASE = os.getenv("REDSHIFT_DATABASE", "dev")
PARAMS = {
    "CURATED_PATH": os.getenv("CURATED_PATH", ""),
    "IAM_ROLE_ARN": os.getenv("IAM_ROLE_ARN", ""),
}
SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
SCHEMA_FILE, LOAD_FILE, CHECKS_FILE = "01_schema.sql", "02_load.sql", "03_dq_checks.sql"
POLL_SECONDS = 2
DONE_STATES = {"FINISHED", "FAILED", "ABORTED"}

logger = logging.getLogger(__name__)


def render(sql: str, params: dict) -> str:
    for key, value in params.items():
        sql = sql.replace("${" + key + "}", value)
    return sql


def split_statements(sql: str) -> list:
    """Drop comment lines and split a script into individual statements."""
    lines = [ln for ln in sql.splitlines() if not ln.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def wait_for(client, statement_id: str) -> dict:
    while True:
        status = client.describe_statement(Id=statement_id)
        if status["Status"] in DONE_STATES:
            if status["Status"] != "FINISHED":
                raise RuntimeError(status.get("Error", status["Status"]))
            return status
        time.sleep(POLL_SECONDS)


def run_script(client, filename: str) -> None:
    """Run a script as one transaction."""
    sql = render((SQL_DIR / filename).read_text(), PARAMS)
    response = client.batch_execute_statement(
        WorkgroupName=WORKGROUP, Database=DATABASE, Sqls=split_statements(sql)
    )
    wait_for(client, response["Id"])
    logger.info("Ran %s", filename)


def run_checks(client) -> None:
    """Run each check query and fail if any reports bad rows."""
    failed = []
    for statement in split_statements((SQL_DIR / CHECKS_FILE).read_text()):
        response = client.execute_statement(
            WorkgroupName=WORKGROUP, Database=DATABASE, Sql=statement
        )
        wait_for(client, response["Id"])
        record = client.get_statement_result(Id=response["Id"])["Records"][0]
        name, failures = record[0]["stringValue"], record[1]["longValue"]
        logger.info("%-26s %s", name, "OK" if failures == 0 else f"FAILED ({failures})")
        if failures:
            failed.append(name)
    if failed:
        raise RuntimeError(f"Data quality checks failed: {', '.join(failed)}")


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["schema", "load", "checks", "all"])
    step = parser.parse_args(argv).step

    if boto3 is None or not WORKGROUP:
        raise SystemExit("Install boto3 and set REDSHIFT_WORKGROUP to run against Redshift.")
    client = boto3.client("redshift-data")

    if step in ("schema", "all"):
        run_script(client, SCHEMA_FILE)
    if step in ("load", "all"):
        run_script(client, LOAD_FILE)
    if step in ("checks", "all"):
        run_checks(client)


if __name__ == "__main__":
    main()