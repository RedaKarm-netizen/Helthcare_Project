# Data Dictionary — Healthcare No-Show Database

**Source file:** `KaggleV2-May-2016.csv` (public Kaggle dataset "Medical Appointment No Shows", Vitória, Brazil)
**Database:** MySQL 8.0.16+ (database `noshow`), built by `scripts/load_db.py` from `sql/schema.sql`.
**Size:** 110,527 appointments · 62,299 unique patients · 81 neighbourhoods
**Period:** appointment dates 2016-04-29 → 2016-06-08 (about 6 weeks; bookings made as early as 2015-11-10)
**Overall no-show rate:** 22,319 / 110,527 = **20.19 % (20.2 %)**

## 1. How the original CSV maps to the 4 tables

| Original CSV column | Goes to table | New column name | Change made |
|---|---|---|---|
| PatientId | patients, appointments, patient_conditions | `patient_id` | Stored as text; 5 ids written like `9377952927E-5` are converted to plain decimals (`93779.52927`) |
| AppointmentID | appointments, patient_conditions | `appointment_id` | none |
| Gender | patients | `gender` | none (`F` / `M`) |
| ScheduledDay | appointments | `scheduled_at` | `2016-04-29T18:38:08Z` → `2016-04-29 18:38:08` |
| AppointmentDay | appointments | `appointment_date` | `2016-04-29T00:00:00Z` → `2016-04-29` (the raw file has no real time of day) |
| Age | appointments | `age` | Impossible value (−1) stored as `NULL` |
| Neighbourhood | locations | `neighbourhood` | Replaced in appointments by `location_id` |
| Scholarship | appointments | `scholarship` | none |
| Hipertension | patient_conditions | `hypertension` | Spelling corrected |
| Diabetes | patient_conditions | `diabetes` | none |
| Alcoholism | patient_conditions | `alcoholism` | none |
| Handcap | patient_conditions | `handicap_level` | Spelling corrected; values 0–4 kept (it is a level, not yes/no) |
| SMS_received | appointments | `sms_received` | none |
| No-show | appointments | `no_show` | `Yes` → 1, `No` → 0 |

## 2. Tables

### `patients` — one row per patient (62,299 rows)
| Column | Type | Rules | Meaning |
|---|---|---|---|
| `patient_id` | VARCHAR(32) | PRIMARY KEY | Anonymised patient number |
| `gender` | CHAR(1) | NOT NULL, must be `F` or `M` | Patient gender (no patient has two different genders in the data) |

### `locations` — one row per neighbourhood (81 rows)
| Column | Type | Rules | Meaning |
|---|---|---|---|
| `location_id` | INT | PRIMARY KEY, auto-number | Internal id (1–81) |
| `neighbourhood` | VARCHAR(100) | NOT NULL, UNIQUE | Neighbourhood where the clinic/hospital is located |

### `appointments` — one row per appointment (110,527 rows)
| Column | Type | Rules | Meaning |
|---|---|---|---|
| `appointment_id` | INT | PRIMARY KEY | Unique appointment number |
| `patient_id` | VARCHAR(32) | FOREIGN KEY → patients | Who the appointment is for |
| `location_id` | INT | FOREIGN KEY → locations | Where it takes place |
| `scheduled_at` | DATETIME | NOT NULL | Date and time the booking was made |
| `appointment_date` | DATE | NOT NULL | Day of the visit |
| `age` | SMALLINT | `NULL` or 0–120 | Patient's age at the appointment |
| `scholarship` | TINYINT | 0 or 1 | 1 = enrolled in the Bolsa Família welfare programme |
| `sms_received` | TINYINT | 0 or 1 | 1 = at least one SMS reminder was sent |
| `no_show` | TINYINT | 0 or 1 | **Target to predict.** 1 = patient did **not** attend |

### `patient_conditions` — health snapshot per appointment (110,527 rows)
| Column | Type | Rules | Meaning |
|---|---|---|---|
| `appointment_id` | INT | PRIMARY KEY, FOREIGN KEY → appointments | One row per appointment |
| `patient_id` | VARCHAR(32) | FOREIGN KEY → patients | Same patient as in appointments |
| `hypertension` | TINYINT | 0 or 1 | Has hypertension |
| `diabetes` | TINYINT | 0 or 1 | Has diabetes |
| `alcoholism` | TINYINT | 0 or 1 | Recorded alcoholism |
| `handicap_level` | TINYINT | 0–4 | Number/level of disabilities recorded (0 = none) |

### View `v_appointments_full`
A saved query joining all four tables into one wide table (like the original CSV, but with clean names). All analysis queries use it.

## 3. Design decisions (and why)

1. **Age and conditions are stored per appointment**, not per patient, because they can change between visits.
2. **`patient_id` is text (VARCHAR)** to keep the 5 decimal ids exact (a number type could merge or round them).
3. **`age = -1` becomes NULL, not a deleted row.** Deleting would change the total from 110,527, which must match Task 2. The proper fix (e.g. median imputation or dropping) is decided and documented in Task 2 (`cleaning_rules.md`).
4. **We do not forbid "visit before booking" in the database.** 5 rows have a visit date earlier than the booking date. A CHECK rule would reject them and break the total. They are reported by query `q12` and handled in Task 2.
5. **Age groups** used in SQL and later in Python (keep identical): 0–12, 13–17, 18–34, 35–49, 50–64, 65+.

## 4. Known data-quality issues found at load time

| Issue | Rows | Handling |
|---|---|---|
| Age = −1 | 1 (appointment 5775010) | `NULL` in database; Task 2 decides final fix |
| Age > 100 (102 ×2, 115 ×5) | 7 | Kept (≤ 120 limit); flagged in Task 2 as suspicious |
| Age = 0 | 3,539 | Valid (babies under 1 year) |
| Visit date before booking date | 5 | Kept; all 5 are no-shows; Task 2 removes/flags them |
| Appointments on Saturday | 39 | Kept (rare but real); only 6 weekdays have data (no Sundays) |
| Patient id in scientific notation | 5 | Converted to plain decimal text |
| Missing values | 0 | None in the raw file |

## 5. What this dataset does NOT contain (limitations)

* **No appointment type** (e.g. check-up vs. specialist) — the project brief lists an "Appointment types" table, but the data has nothing to fill it. We do not invent one.
* **Only ~6 weeks** of appointment dates, so yearly/seasonal patterns cannot be studied.
* **Neighbourhood is only a name** — no coordinates, so maps are replaced by bar charts.
* Whether an SMS was received is a yes/no flag with no date or count.
