"""Clean the raw Kaggle CSV and build the model-ready features.

    python scripts/clean_data.py

Writes clean_appointments.csv, sample_200.csv and outputs/cleaning_log.json.
The rules themselves are documented in docs/cleaning_rules.md.
"""

import json
from decimal import Decimal
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW_CSV = ROOT / "data" / "raw" / "KaggleV2-May-2016.csv"
CLEAN_CSV = ROOT / "data" / "processed" / "clean_appointments.csv"
SAMPLE_CSV = ROOT / "data" / "processed" / "sample_200.csv"
LOG_JSON = ROOT / "outputs" / "cleaning_log.json"

MAX_PLAUSIBLE_AGE = 110       # rule R3: older than this is treated as a data error
SAMPLE_SIZE = 200
RANDOM_SEED = 42              # a fixed seed = the "random" sample is the same every run

AGE_BINS = [-1, 12, 17, 34, 49, 64, 200]
AGE_LABELS = ["0-12", "13-17", "18-34", "35-49", "50-64", "65+"]   # same groups as the SQL queries
WEEKDAYS_IN_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def fix_patient_id(raw: str) -> str:
    """Five ids are written like '9377952927E-5'. Turn them into plain digits (same as load_db.py)."""
    raw = str(raw).strip()
    return raw if raw.isdigit() else format(Decimal(raw), "f")


def add_previous_no_shows(df: pd.DataFrame) -> pd.DataFrame:
    """
    prev_appointments / prev_no_shows = how many EARLIER appointments this patient had,
    and how many of those were missed.

    NO-LEAKAGE RULE (very important for machine learning):
      An appointment's outcome is only known once its day has passed. So for an appointment
      on day D we count only the patient's appointments on days STRICTLY BEFORE D.
      Appointments of the same patient on the same day are NOT counted (their results are
      not known yet), and future appointments are never counted.
    """
    # 1) one row per (patient, day) with that day's number of visits and of no-shows
    per_day = (df.groupby(["patient_id", "appointment_date"])
                 .agg(day_appts=("no_show", "size"), day_no_shows=("no_show", "sum"))
                 .reset_index()
                 .sort_values(["patient_id", "appointment_date"]))
    # 2) running totals per patient, then subtract the day itself  ->  "before this day"
    grouped = per_day.groupby("patient_id")
    per_day["prev_appointments"] = grouped["day_appts"].cumsum() - per_day["day_appts"]
    per_day["prev_no_shows"] = grouped["day_no_shows"].cumsum() - per_day["day_no_shows"]
    # 3) attach back to every appointment
    return df.merge(per_day[["patient_id", "appointment_date", "prev_appointments", "prev_no_shows"]],
                    on=["patient_id", "appointment_date"], how="left")


def main() -> None:
    log = {}
    raw = pd.read_csv(RAW_CSV, dtype={"PatientId": str})     # read ids as text, not numbers
    log["raw_rows"] = len(raw)
    log["raw_no_show_rate_pct"] = round(100 * (raw["No-show"] == "Yes").mean(), 2)
    df = raw.rename(columns={
        "PatientId": "patient_id", "AppointmentID": "appointment_id", "Gender": "gender",
        "ScheduledDay": "scheduled_at", "AppointmentDay": "appointment_date", "Age": "age",
        "Neighbourhood": "neighbourhood", "Scholarship": "scholarship",
        "Hipertension": "hypertension",           # spelling fixed
        "Diabetes": "diabetes", "Alcoholism": "alcoholism",
        "Handcap": "handicap",                    # spelling fixed
        "SMS_received": "sms_received", "No-show": "no_show",
    })
    df["patient_id"] = df["patient_id"].map(fix_patient_id)
    df["scheduled_at"] = pd.to_datetime(df["scheduled_at"]).dt.tz_localize(None)
    df["appointment_date"] = pd.to_datetime(df["appointment_date"]).dt.tz_localize(None).dt.normalize()
    df["neighbourhood"] = df["neighbourhood"].str.strip()
    df["no_show"] = df["no_show"].map({"No": 0, "Yes": 1}).astype("int8")   # target: 1 = did NOT come
    assert df["no_show"].notna().all()
    before = len(df)
    pre_booking = df["appointment_date"] < df["scheduled_at"].dt.normalize()      # R1
    df = df[~pre_booking]
    log["R1_removed_visit_before_booking"] = int(before - len(df))

    before = len(df)
    df = df[df["age"] >= 0]                                                        # R2
    log["R2_removed_negative_age"] = int(before - len(df))

    before = len(df)
    df = df[df["age"] <= MAX_PLAUSIBLE_AGE]                                        # R3
    log["R3_removed_age_over_110"] = int(before - len(df))

    df = df.reset_index(drop=True)
    df["has_handicap"] = (df["handicap"] > 0).astype("int8")                       # R8
    df["lead_days"] = (df["appointment_date"] - df["scheduled_at"].dt.normalize()).dt.days   # F1
    df["appointment_weekday"] = df["appointment_date"].dt.day_name()               # F2
    df["age_group"] = pd.cut(df["age"], bins=AGE_BINS, labels=AGE_LABELS).astype(str)   # F4
    df = add_previous_no_shows(df)
    df = df.sort_values(["appointment_date", "scheduled_at", "appointment_id"]).reset_index(drop=True)
    columns = ["appointment_id", "patient_id", "gender", "age", "age_group", "neighbourhood",
               "scholarship", "hypertension", "diabetes", "alcoholism", "handicap", "has_handicap",
               "sms_received", "scheduled_at", "appointment_date", "lead_days",
               "appointment_weekday", "prev_appointments", "prev_no_shows", "no_show"]
    df = df[columns]
    assert df["appointment_id"].is_unique
    assert df.isna().sum().sum() == 0, "unexpected missing values"
    assert (df["lead_days"] >= 0).all()
    assert df["age"].between(0, MAX_PLAUSIBLE_AGE).all()
    assert set(df["no_show"].unique()) == {0, 1}
    assert df["appointment_weekday"].isin(WEEKDAYS_IN_ORDER).all()

    log["clean_rows"] = len(df)
    log["rows_removed_total"] = log["raw_rows"] - len(df)
    log["clean_no_shows"] = int(df["no_show"].sum())
    log["clean_no_show_rate_pct"] = round(100 * df["no_show"].mean(), 2)
    # appointment_date has no time part, so write it as a plain date:
    tmp = df.copy()
    tmp["appointment_date"] = tmp["appointment_date"].dt.strftime("%Y-%m-%d")
    tmp["scheduled_at"] = tmp["scheduled_at"].dt.strftime("%Y-%m-%d %H:%M:%S")
    CLEAN_CSV.parent.mkdir(parents=True, exist_ok=True)     # a fresh clone of the repo has no data/processed folder yet
    tmp.to_csv(CLEAN_CSV, index=False)
    # same ~20 % no-show share as the full data; features were built before sampling
    n_yes = round(SAMPLE_SIZE * df["no_show"].mean())
    sample = pd.concat([
        tmp[tmp["no_show"] == 1].sample(n=n_yes, random_state=RANDOM_SEED),
        tmp[tmp["no_show"] == 0].sample(n=SAMPLE_SIZE - n_yes, random_state=RANDOM_SEED),
    ]).sample(frac=1, random_state=RANDOM_SEED).reset_index(drop=True)      # shuffle the rows
    sample.to_csv(SAMPLE_CSV, index=False)
    log["sample_rows"] = len(sample)
    log["sample_no_show_rate_pct"] = round(100 * sample["no_show"].mean(), 2)

    LOG_JSON.parent.mkdir(parents=True, exist_ok=True)
    LOG_JSON.write_text(json.dumps(log, indent=2), encoding="utf-8")

    print("CLEANING SUMMARY")
    for k, v in log.items():
        print(f"  {k:<36} {v}")
    print(f"\nSaved: {CLEAN_CSV.relative_to(ROOT)}  and  {SAMPLE_CSV.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
