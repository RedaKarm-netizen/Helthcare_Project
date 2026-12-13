"""Run every query in sql/queries.sql and save each result as a CSV.

    python scripts/run_queries.py    # writes outputs/query_results/<name>.csv

Queries are split on their '-- name: ...' marker lines.
"""

import argparse
import csv
import re
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_common import add_connection_args, connect   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
QUERIES_PATH = ROOT / "sql" / "queries.sql"
OUT_DIR = ROOT / "outputs" / "query_results"


def split_queries(sql_text: str) -> dict:
    """Return {query_name: sql_text} using the '-- name:' markers."""
    # re.split with a capture group keeps the names: [header, name1, body1, name2, body2, ...]
    parts = re.split(r"^-- name:\s*(\S+)\s*$", sql_text, flags=re.MULTILINE)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def as_text(value) -> str:
    """MySQL returns SUM() as Decimal; write whole numbers without a decimal point."""
    if isinstance(value, Decimal) and value == value.to_integral_value():
        return str(int(value))
    return "" if value is None else str(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the analysis queries on MySQL.")
    add_connection_args(parser)
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    queries = split_queries(QUERIES_PATH.read_text(encoding="utf-8"))
    conn = connect(args)
    try:
        with conn.cursor() as cur:
            for name, sql in queries.items():
                cur.execute(sql)                       # no parameters: the text is sent as it is
                headers = [d[0] for d in cur.description]   # column names
                rows = cur.fetchall()
                out_file = OUT_DIR / f"{name}.csv"
                with open(out_file, "w", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
                    writer.writerows([[as_text(v) for v in r] for r in rows])
                print(f"{name:<40} {len(rows):>3} rows -> {out_file.relative_to(ROOT)}")
    finally:
        conn.close()
    print(f"\nDone: {len(queries)} queries exported.")


if __name__ == "__main__":
    main()
