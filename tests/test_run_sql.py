from src import run_sql


def test_render_fills_placeholders():
    sql = "COPY t FROM '${CURATED_PATH}' IAM_ROLE '${IAM_ROLE_ARN}'"
    out = run_sql.render(sql, {"CURATED_PATH": "s3://b/c/", "IAM_ROLE_ARN": "arn:x"})
    assert out == "COPY t FROM 's3://b/c/' IAM_ROLE 'arn:x'"


def test_split_statements_ignores_comments_and_blanks():
    sql = "-- a comment\nSELECT 1;\n\n-- another\nSELECT 2;\n"
    assert run_sql.split_statements(sql) == ["SELECT 1", "SELECT 2"]


def test_every_sql_file_splits_into_statements():
    for path in run_sql.SQL_DIR.glob("*.sql"):
        assert run_sql.split_statements(path.read_text())

def test_parse_args_accepts_glue_style_arguments():
    args = run_sql.parse_args(["--step", "load", "--sql-dir", ".", "--JOB_NAME", "x"])
    assert args.step == "load"