"""Create the MySQL database from the raw Kaggle CSV.

    export MYSQL_PASSWORD=...        # PowerShell: $env:MYSQL_PASSWORD = '...'
    python scripts/load_db.py

Builds the tables from sql/schema.sql, inserts in one transaction, then checks the row counts.
"""

import argparse
import csv
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from db_common import add_connection_args, connect, split_statements   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CSV = ROOT / "data" / "raw" / "KaggleV2-May-2016.csv"
DEFAULT_SCHEMA = ROOT / "sql" / "schema.sql"

EXPECTED_ROWS = 110_527       # must match the cleaning step
EXPECTED_NOSHOW_PCT = 20.2    # must match the cleaning step (rounded to 1 decimal)
CHUNK = 5000                  # rows sent to MySQL per batch


# parsing helpers
def parse_patient_id(raw: str) -> str:
    """
    Turn the patient id text into a clean string.

    Most ids look like '29872499824296'. But 5 rows are written in scientific notation, e.g.
    '9377952927E-5' (= 93779.52927). Decimal() understands that notation exactly (no rounding errors)
    and format(..., 'f') writes it back as normal digits.
    """
    raw = raw.strip()
    if raw.isdigit():
        return raw
    return format(Decimal(raw), "f")


def parse_timestamp(raw: str) -> str:
    """'2016-04-29T18:38:08Z' -> '2016-04-29 18:38:08' (the format MySQL's DATETIME accepts)."""
    return raw.strip().replace("T", " ").replace("Z", "")


def parse_date(raw: str) -> str:
    """'2016-04-29T00:00:00Z' -> '2016-04-29' (the visit day, no time)."""
    return raw.strip()[:10]


def parse_age(raw: str, appointment_id: int, problems: list):
    """Return the age as an int, or None (= unknown) if it is impossible (rule: 0 <= age <= 120).
    The real fix for these rows happens in the cleaning step (docs/cleaning_rules.md)."""
    age = int(raw)
    if age < 0 or age > 120:
        problems.append(f"appointment {appointment_id}: impossible age {age} -> stored as NULL")
        return None
    return age


def parse_no_show(raw: str) -> int:
    """'Yes' (patient did not come) -> 1, 'No' (patient came) -> 0."""
    value = raw.strip().lower()
    if value == "yes":
        return 1
    if value == "no":
        return 0
    raise ValueError(f"Unexpected No-show value: {raw!r}")


def insert_in_chunks(cur, sql: str, rows: list) -> None:
    for i in range(0, len(rows), CHUNK):
        cur.executemany(sql, rows[i:i + CHUNK])


# Main work
def build_database(args) -> None:
    if not args.csv.exists():
        sys.exit(f"ERROR: CSV not found at {args.csv}")

    # read and parse the CSV
    patients, locations = {}, {}          # patient_id -> gender ; neighbourhood -> location_id
    appointment_rows, condition_rows, problems = [], [], []
    with open(args.csv, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):     # each row becomes a dictionary
            appt_id = int(row["AppointmentID"])
            patient_id = parse_patient_id(row["PatientId"])
            neighbourhood = row["Neighbourhood"].strip()
            patients.setdefault(patient_id, row["Gender"].strip())
            if neighbourhood not in locations:
                locations[neighbourhood] = len(locations) + 1          # 1, 2, 3, ...
            appointment_rows.append((
                appt_id, patient_id, locations[neighbourhood],
                parse_timestamp(row["ScheduledDay"]), parse_date(row["AppointmentDay"]),
                parse_age(row["Age"], appt_id, problems),
                int(row["Scholarship"]), int(row["SMS_received"]), parse_no_show(row["No-show"]),
            ))
            condition_rows.append((appt_id, patient_id, int(row["Hipertension"]),   # raw spelling has a typo
                                   int(row["Diabetes"]), int(row["Alcoholism"]), int(row["Handcap"])))
    print(f"[1/4] CSV parsed: {len(appointment_rows):,} appointments, "
          f"{len(patients):,} patients, {len(locations)} neighbourhoods")

    conn = connect(args, create_database=True)
    try:
        # create the tables from schema.sql
        with conn.cursor() as cur:
            for statement in split_statements(args.schema.read_text(encoding="utf-8")):
                cur.execute(statement)
        conn.commit()
        print(f"[2/4] Tables created from {args.schema.name}")

        # insert parents first, then children
        with conn.cursor() as cur:
            insert_in_chunks(cur, "INSERT INTO patients (patient_id, gender) VALUES (%s, %s)",
                             list(patients.items()))
            insert_in_chunks(cur, "INSERT INTO locations (location_id, neighbourhood) VALUES (%s, %s)",
                             [(i, n) for n, i in locations.items()])
            insert_in_chunks(cur, """INSERT INTO appointments
                (appointment_id, patient_id, location_id, scheduled_at, appointment_date,
                 age, scholarship, sms_received, no_show)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""", appointment_rows)
            insert_in_chunks(cur, """INSERT INTO patient_conditions
                (appointment_id, patient_id, hypertension, diabetes, alcoholism, handicap_level)
                VALUES (%s, %s, %s, %s, %s, %s)""", condition_rows)
        conn.commit()                       # only now is everything saved at once
        print("[3/4] Data inserted into the 4 tables")

        # verify
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*), SUM(no_show) FROM appointments")
            total, no_shows = cur.fetchone()
            cur.execute("""SELECT COUNT(*) FROM appointments a
                           LEFT JOIN patients p ON p.patient_id = a.patient_id
                           WHERE p.patient_id IS NULL""")
            orphans = cur.fetchone()[0]
    except Exception:
        conn.rollback()                     # undo a half-finished load
        raise
    finally:
        conn.close()

    total, no_shows = int(total), int(no_shows)
    rate = round(100 * no_shows / total, 1)
    print(f"[4/4] Check: total = {total:,} (expected {EXPECTED_ROWS:,}); "
          f"no-show rate = {rate}% (expected {EXPECTED_NOSHOW_PCT}%)")
    if total != EXPECTED_ROWS:
        sys.exit(f"CHECK FAILED: expected {EXPECTED_ROWS} rows but loaded {total}")
    if rate != EXPECTED_NOSHOW_PCT:
        sys.exit(f"CHECK FAILED: expected {EXPECTED_NOSHOW_PCT}% no-shows but got {rate}%")
    if orphans:
        sys.exit(f"CHECK FAILED: {orphans} appointments point to a missing patient")

    print(f"\nAll checks passed. MySQL database '{args.database}' is ready.")
    if problems:
        print(f"\nData-quality notes ({len(problems)}):")
        for p in problems:
            print("  -", p)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the no-show CSV into MySQL.")
    add_connection_args(parser)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="path to the original CSV")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA, help="path to schema.sql")
    build_database(parser.parse_args())
