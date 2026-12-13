"""Run every pipeline step in order.

    python run_pipeline.py            # everything, about 7 minutes
    python run_pipeline.py --quick    # skip the full-data model run
    python run_pipeline.py --skip-db  # skip steps 1-2 (they need a MySQL server)

Steps 1-2 read MYSQL_PASSWORD and talk to MySQL; the rest only use CSV files.
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

STEPS = [
    ("1  Load the MySQL database", ["scripts/load_db.py"], False),
    ("2  Run the 12 SQL queries", ["scripts/run_queries.py"], False),
    ("3  Clean the data, build features and the 200-row sample", ["scripts/clean_data.py"], False),
    ("4  Build the EDA notebook", ["scripts/build_notebook.py"], False),
    ("5  Train on the 200-row sample (rehearsal)", ["scripts/train_models.py", "--data", "data/processed/sample_200.csv", "--out", "outputs/model_sample"], False),
    ("6  Train on the full data (slow)", ["scripts/train_models.py", "--data", "data/processed/clean_appointments.csv", "--out", "outputs/model"], True),
    ("7  Export the model card (for the API and the report)", ["scripts/export_model_card.py"], True),
    ("8  Build the stand-alone dashboard", ["scripts/build_dashboard.py"], False),
]

# the two steps that need a MySQL server (everything after them works from CSV files only)
DB_SCRIPTS = ("scripts/load_db.py", "scripts/run_queries.py")


def main():
    ap = argparse.ArgumentParser(description="Run the whole project pipeline.")
    ap.add_argument("--quick", action="store_true", help="skip step 6 (the slow full-data training) and the dashboard that needs it")
    ap.add_argument("--skip-db", action="store_true", help="skip steps 1-2 (they need a running MySQL server)")
    args = ap.parse_args()
    raw = ROOT / "data" / "raw" / "KaggleV2-May-2016.csv"
    if not raw.exists():
        sys.exit(f"Put the Kaggle file here first: {raw}\n(Download 'Medical Appointment No Shows' from kaggle.com; see README.md)")

    t0 = time.time()
    for name, cmd, slow in STEPS:
        if args.skip_db and cmd[0] in DB_SCRIPTS:
            print(f"\n=== {name}  -> skipped (--skip-db)")
            continue
        if args.quick and (slow or cmd[0].endswith("build_dashboard.py")):
            print(f"\n=== {name}  -> skipped (--quick)")
            continue
        print(f"\n=== {name}", flush=True)
        t1 = time.time()
        result = subprocess.run([PY] + cmd, cwd=ROOT)
        if result.returncode != 0:
            hint = ("\nNo MySQL server available right now? Run everything else with:  python run_pipeline.py --skip-db"
                    if cmd[0] in DB_SCRIPTS else "")
            sys.exit(f"\nSTEP FAILED: {name}\nFix the error above, then run again.{hint}")
        print(f"--- done in {time.time() - t1:.0f}s", flush=True)
    print(f"\nAll steps finished in {(time.time() - t0) / 60:.1f} minutes.")
    print("Next:  open dashboard/noshow_dashboard.html  (or:  python dashboard/app.py)")


if __name__ == "__main__":
    main()
