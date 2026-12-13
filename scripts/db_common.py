"""MySQL connection helpers shared by load_db.py and run_queries.py."""

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def add_connection_args(parser: argparse.ArgumentParser) -> None:
    """--host --port --user --database. The PASSWORD is deliberately NOT a command-line option
    (command lines are visible to other users and saved in shell history); use MYSQL_PASSWORD."""
    parser.add_argument("--host", default=os.environ.get("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.environ.get("MYSQL_USER", "root"))
    parser.add_argument("--database", default=os.environ.get("MYSQL_DATABASE", "noshow"))


def connect(args, create_database: bool = False):
    """Open a MySQL connection. With create_database=True the database is created first if missing."""
    try:
        import pymysql
    except ImportError:
        sys.exit("The 'pymysql' library is missing. Install it with:  pip install pymysql")

    password = os.environ.get("MYSQL_PASSWORD", "")
    common = dict(host=args.host, port=args.port, user=args.user, password=password,
                  charset="utf8mb4", autocommit=False)
    try:
        if create_database:
            # database names cannot be sent as a normal parameter, so only allow safe characters
            if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", args.database):
                sys.exit("ERROR: the database name may only contain letters, digits and underscore.")
            boot = pymysql.connect(**common)
            with boot.cursor() as cur:
                cur.execute(f"CREATE DATABASE IF NOT EXISTS `{args.database}` "
                            "CHARACTER SET utf8mb4 COLLATE utf8mb4_bin")
            boot.commit()
            boot.close()
        return pymysql.connect(database=args.database, **common)
    except pymysql.err.OperationalError as e:
        sys.exit(f"ERROR: could not connect to MySQL at {args.host}:{args.port} as '{args.user}': {e}\n"
                 "Is the server running? Is MYSQL_PASSWORD set correctly?")


def split_statements(sql_text: str) -> list:
    """Split a .sql file into single statements: drop '--' comment text, then cut at ';'."""
    no_comments = "\n".join(re.sub(r"--.*$", "", line) for line in sql_text.splitlines())
    return [s.strip() for s in no_comments.split(";") if s.strip()]
