# Cleaning Rules — Healthcare No-Show Project (Task 2)

Script: `scripts/clean_data.py` · Input: raw `KaggleV2-May-2016.csv` · Output: `data/processed/clean_appointments.csv`, `data/processed/sample_200.csv`

**Principle:** change as little as possible, and write down every change. A row is removed only when its values are *impossible*, never because it is unusual.

## 1. Row reconciliation (how Task 1 and Task 2 numbers fit together)

| Step | Rows | No-shows | No-show rate |
|---|---:|---:|---:|
| Raw file = Task 1 database (110,527) | **110,527** | 22,319 | **20.2 %** (20.19) |
| R1 remove: visit date before booking date | −5 | −5 | |
| R2 remove: age < 0 | −1 | 0 | |
| R3 remove: age > 110 | −5 | −3 | |
| **Clean file (`clean_appointments.csv`)** | **110,516** | 22,311 | **20.2 %** (20.19) |

Only 11 rows (0.01 %) are removed, so the headline figures are unchanged: **110,527 raw / 110,516 clean, 20.2 % no-show in both.**
When a report quotes "110,527", it means the raw data; models and the dashboard use the 110,516 clean rows.

## 2. Errors fixed

| ID | Problem found | Rows | Decision | Why |
|---|---|---:|---|---|
| **R1** | Visit date is *earlier* than the booking date (e.g. booked 10 May, visit 9 May) | 5 | **Remove** | Impossible in time. We cannot know which of the two dates is wrong, so the row cannot be repaired. All 5 are labelled "no-show", which hints at a recording error. Impact on the overall rate: none (20.19 % before and after). |
| **R2** | Age = −1 (appointment 5775010) | 1 | **Remove** | An age cannot be negative and one row is too few to justify guessing a value (imputing the median would invent data). In the SQL database it was stored as `NULL` so Task 1 totals stayed at 110,527. |
| **R3** | Age = 115 (5 rows; 4 belong to one patient, 1 to another) | 5 | **Remove** (rule: age > 110) | Nobody in this clinic population is realistically 115; the repeated value looks like a placeholder. The limit of 110 is a judgement call; it only affects these 5 rows. |
| **R4** | Age = 102 (2 rows) | 2 | **Keep** | Very rare but possible. Not an impossible value. |

## 3. Unusual values that were checked and deliberately KEPT

| Observation | Rows | Decision |
|---|---:|---|
| Age = 0 | 3,539 | Keep: babies under 1 year are normal in a clinic. None has a chronic condition recorded, which is consistent. |
| Alcoholism = 1 for patients under 18 | 24 | Keep and flag: unusual but not impossible; we cannot verify. Too few rows to affect any result. |
| Visits on Saturday | 39 | Keep: only 39 rows (0.04 %), so weekday analysis treats Saturday as "too small to interpret". No visits on Sunday. |
| Handicap values 2, 3, 4 | 199 | Keep as a level 0–4 (see R8). |
| Same patient with several appointments on the same day | 8,719 | Keep: could be different doctors/exams. Handled carefully in feature F3. |
| Missing values | 0 | None exist in the raw file, so no imputation is needed. |
| Duplicate rows / duplicate appointment ids | 0 | None. |

## 4. Format changes

| ID | Change |
|---|---|
| **R5** | `PatientId` read as **text** and 5 ids written in scientific notation (`9377952927E-5`) converted to plain digits. Reading them as numbers would round them or turn two patients into one. |
| **R6** | Column names changed to `snake_case`; spelling fixed: `Hipertension` → `hypertension`, `Handcap` → `handicap`; `No-show` → `no_show`, `SMS_received` → `sms_received`, `AppointmentID` → `appointment_id`, etc. |
| **R7** | **Target:** `no_show` = **1 if the patient did NOT come** ("Yes" in the raw file), **0 if they came** ("No"). Careful: in the raw data "No-show = No" means the patient *attended*. |
| **R8** | `handicap` kept as a level 0–4 (it is not a yes/no column), plus a new yes/no helper `has_handicap` (1 if level > 0). |
| **R9** | Dates parsed as real dates. The raw `AppointmentDay` always has time `00:00:00` (the time was never recorded), so `appointment_date` is a plain date; `scheduled_at` keeps the booking time. |

## 5. New features

| ID | Feature | Definition | Notes |
|---|---|---|---|
| **F1** | `lead_days` | appointment date − booking date, in days | 0 = same-day booking. Always ≥ 0 after R1. Known at booking time → safe to use. |
| **F2** | `appointment_weekday` | name of the weekday of the visit | Monday … Saturday |
| **F3** | `prev_appointments`, `prev_no_shows` | For the same patient: number of earlier appointments, and how many of them were missed | **No leakage:** only appointments on days *strictly before* this visit's day are counted. An appointment's result is only known after its day has passed, so same-day and future appointments are never counted. Verified against a slow brute-force calculation on 3,000 random rows: 0 mismatches. A patient's first appointment always has 0. |
| **F4** | `age_group` | 0-12, 13-17, 18-34, 35-49, 50-64, 65+ | Same bands as the SQL queries. |

**Why sort chronologically?** If "previous no-shows" were calculated on an unsorted file, a row could count outcomes from the future, and the model would look far better in testing than it would in real use (this is called *data leakage*).

**Two further leakage warnings for Task 3:**
1. `patient_id` and `appointment_id` must be excluded from model inputs (they identify rows, they do not describe behaviour).
2. `prev_no_shows` depends on the patient's history in this dataset. For the **first weeks** of data every patient has an empty history, so the feature is naturally weaker there. This is a limitation, not an error.

## 6. The 200-row sample

* `sample_200.csv` = 200 **real** rows (not invented), picked at random with a fixed seed (`42`) so everyone on the team gets the same file.
* **Stratified**: 40 no-shows + 160 attended = 20.0 % no-show, close to the real 20.2 %. A fully random pick could easily contain only 30 or 50 no-shows; stratifying keeps both classes represented.
* Features (`prev_no_shows` etc.) were calculated on the **full** clean data **before** sampling, so they stay correct.
* Use it only to test code quickly. 200 rows are far too few to draw conclusions; real results come from the full file.

## 7. How to reproduce

```
python scripts/clean_data.py
```
Run summary is also saved in `outputs/cleaning_log.json`.
