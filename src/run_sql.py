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
# Configuration (each value can also be passed as a command-line argument)
# --------------------------------------------------------------------------- #
DEFAULT_WORKGROUP = os.getenv("REDSHIFT_WORKGROUP")
DEFAULT_DATABASE = os.getenv("REDSHIFT_DATABASE", "earthquakes")
DEFAULT_CURATED_PATH = os.getenv("CURATED_PATH", "")
DEFAULT_IAM_ROLE_ARN = os.getenv("IAM_ROLE_ARN", "")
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


def run_script(client, target: dict, sql_file: Path, params: dict) -> None:
    """Run a script as one transaction."""
    statements = split_statements(render(sql_file.read_text(), params))
    response = client.batch_execute_statement(**target, Sqls=statements)
    wait_for(client, response["Id"])
    logger.info("Ran %s", sql_file.name)


def run_checks(client, target: dict, sql_file: Path) -> None:
    """Run each check query and fail if any reports bad rows."""
    failed = []
    for statement in split_statements(sql_file.read_text()):
        response = client.execute_statement(**target, Sql=statement)
        wait_for(client, response["Id"])
        record = client.get_statement_result(Id=response["Id"])["Records"][0]
        name, failures = record[0]["stringValue"], record[1]["longValue"]
        logger.info("%-26s %s", name, "OK" if failures == 0 else f"FAILED ({failures})")
        if failures:
            failed.append(name)
    if failed:
        raise RuntimeError(f"Data quality checks failed: {', '.join(failed)}")


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", choices=["schema", "load", "checks", "all"], default="all")
    parser.add_argument("--workgroup", default=DEFAULT_WORKGROUP)
    parser.add_argument("--database", default=DEFAULT_DATABASE)
    parser.add_argument("--curated-path", default=DEFAULT_CURATED_PATH)
    parser.add_argument("--iam-role-arn", default=DEFAULT_IAM_ROLE_ARN)
    parser.add_argument("--sql-dir", type=Path, default=SQL_DIR)
    # Glue adds its own arguments, so ignore unknown ones.
    args, _ = parser.parse_known_args(argv)
    return args


def main(argv=None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = parse_args(argv)

    if boto3 is None or not args.workgroup:
        raise SystemExit("Install boto3 and set --workgroup to run against Redshift.")
    client = boto3.client("redshift-data")
    target = {"WorkgroupName": args.workgroup, "Database": args.database}
    params = {"CURATED_PATH": args.curated_path, "IAM_ROLE_ARN": args.iam_role_arn}

    if args.step in ("schema", "all"):
        run_script(client, target, args.sql_dir / SCHEMA_FILE, params)
    if args.step in ("load", "all"):
        run_script(client, target, args.sql_dir / LOAD_FILE, params)
    if args.step in ("checks", "all"):
        run_checks(client, target, args.sql_dir / CHECKS_FILE)


if __name__ == "__main__":
    main()