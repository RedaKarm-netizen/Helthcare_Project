# Healthcare Appointment No-Show Prediction

An end-to-end analytics and machine-learning case study (Digital Egypt Pioneers Initiative): from a raw CSV to a MySQL database, a cleaned dataset, an exploratory analysis, prediction models, a dashboard and a business report.

**Question:** about 1 in 5 booked appointments is missed (20.2 %). Which appointments are most at risk, and how can a clinic use that responsibly?

**Data:** the public Kaggle dataset *Medical Appointment No Shows* (file `KaggleV2-May-2016.csv`; 110,527 appointments in Vitória, Brazil, 29 Apr – 8 Jun 2016). The file is **not** included in this repository (see [Getting the data](#getting-the-data)).

> **Read this first:** the models are a *decision-support prototype*. They rank appointments by risk with moderate accuracy and must never be used to refuse or delay care. See [`docs/report.md`](docs/report.md), sections 6 (Responsible use) and 7 (Limitations).

**Project materials**

* Presentation: [`presentation/noshow_presentation.pptx`](presentation/noshow_presentation.pptx)
* Infographic: [`infographic/noshow_infographic.png`](infographic/noshow_infographic.png)
* Repository: <https://github.com/RedaKarm-netizen/Helthcare_Project>

**Team (DEPI — AI & Data Science)**

| Member | Task | Main deliverables |
|---|---|---|
| **Abd Elrahman Sami** | Task 1 — Database & SQL | `sql/schema.sql`, `scripts/load_db.py`, `sql/queries.sql`, data dictionary, the 12 query result files |
| **Khaled Azmy** | Task 2 — Cleaning & EDA | cleaning rules, `clean_appointments.csv`, EDA notebook, 9 EDA charts, cleaning log |
| **Reda Karam** | Task 3 — Machine Learning | comparison of 5 models, Random Forest, model card, fairness and time checks, predictions |
| **Abd Elrahman Walled** | Task 4 — Dashboard, report & repository | stand-alone and Dash dashboards, business report, README, tests, API/Docker packaging |

All four members reviewed the results, the presentation and the infographic together.

---

## 1. Three ways to start

**A. Just look (nothing to install).**
* Double-click `dashboard/noshow_dashboard.html` — the interactive dashboard (works offline, in any browser).
* Open `docs/report.md` — the business report.
* Open `notebooks/01_eda.ipynb` — the exploratory analysis with all charts.

**B. Rebuild everything from the raw file** (needs Python 3.11 or newer and, for steps 1–2, a MySQL server):

```bash
pip install -r requirements.txt
# put KaggleV2-May-2016.csv into data/raw/   (see "Getting the data")
docker compose up -d                          # a practice MySQL server (or use your own, see "The MySQL database" below)
export MYSQL_PASSWORD='noshow-pass'           # Windows PowerShell:  $env:MYSQL_PASSWORD = 'noshow-pass'
python run_pipeline.py            # all 8 steps, a few minutes (model training is the slow part)
python run_pipeline.py --quick    # skips the slow full-data model and what depends on it
python run_pipeline.py --skip-db  # skips steps 1-2, the only ones that need MySQL
```

If a step fails, the run stops and shows which one.

**C. Check that nothing is broken:**

```bash
python -m unittest discover tests -v
```

Tests whose input files do not exist yet (or that need a MySQL server that is not running) are *skipped*, not failed.

---

## 2. What is in each folder

```
.
├── README.md                  <- you are here
├── requirements.txt           everything needed to run the project
├── requirements-api.txt       the minimum for the optional API / Docker image
├── run_pipeline.py            rebuilds everything from the raw CSV, step by step
│
├── data/
│   ├── raw/                   put KaggleV2-May-2016.csv here (not in the repo)
│   ├── processed/             clean_appointments.csv (110,516 rows) + sample_200.csv
│
├── docker-compose.yml         OPTIONAL: starts a practice MySQL server (docker compose up -d)
├── sql/                       schema.sql (4 tables + rules, MySQL) and queries.sql (12 queries, MySQL)
├── scripts/                   one script per step (load_db, run_queries, clean_data, build_notebook,
│                              train_models, export_model_card, build_dashboard) + db_common.py (MySQL connection)
├── notebooks/                 01_eda.ipynb (the EDA) and eda_source.py (its readable source)
│
├── outputs/
│   ├── query_results/         the 12 SQL results as CSV (rewritten by scripts/run_queries.py)
│   ├── figures/               EDA charts (PNG)
│   ├── model/                 FULL-data results: predictions.csv, model_metrics.json, model.joblib,
│   │                          model_comparison.md, model_card.json, fairness tables, charts
│   └── model_sample/          the same files from the 200-row rehearsal run (numbers are noise)
│
├── dashboard/                 noshow_dashboard.html (stand-alone), app.py (Dash version), core.py (shared
│                              calculations), web/ and template.html (the HTML dashboard's parts)
├── api/                       OPTIONAL FastAPI service with safeguards (main.py, schemas.py, service.py)
├── Dockerfile                 OPTIONAL: packages the API into a container
├── docs/                      report.md, cleaning_rules.md, data_dictionary.md
├── presentation/              noshow_presentation.pptx (12-slide project overview)
├── infographic/               noshow_infographic.png (one-page summary) + its HTML source
└── tests/                     test_project.py (43 automatic checks)
```

---

## 3. Deliverables by task

| Task | Files |
|---|---|
| **1 — Database & SQL** | `sql/schema.sql`, `scripts/load_db.py`, `sql/queries.sql`, `docs/data_dictionary.md`, `outputs/query_results/*.csv` (+ `scripts/run_queries.py`, `scripts/db_common.py`, `docker-compose.yml`) |
| **2 — Cleaning & EDA** | `data/processed/clean_appointments.csv`, `data/processed/sample_200.csv`, `docs/cleaning_rules.md`, `notebooks/01_eda.ipynb`, `outputs/figures/*.png` (+ `scripts/clean_data.py`) |
| **3 — Machine learning** | `outputs/model/predictions.csv`, `model_metrics.json`, `model.joblib`, `model_comparison.md` (+ `scripts/train_models.py`) |
| **4 — Dashboard, report, repo** | `dashboard/`, `docs/report.md`, this README, `requirements.txt`, `tests/`; optional `api/` and `Dockerfile` |

**Numbers that must agree everywhere** (the tests check them): 110,527 raw appointments with a **20.2 %** no-show rate; 110,516 after cleaning (11 impossible rows removed), still 20.2 %.

---

## 4. Libraries used

Everything is installed with `pip install -r requirements.txt`; `requirements-api.txt` holds the minimal, exactly pinned set for the API/Docker image.

| Library / tool | Version used | Used for |
|---|---|---|
| Python | 3.14 (also tested on 3.13) | running the pipeline, scripts and tests |
| pandas | 3.1.2 | reading, cleaning and grouping the appointment data |
| NumPy | 2.5.5 | numeric operations under pandas and scikit-learn |
| SciPy | 1.18.1 | statistics used by the modelling code |
| scikit-learn | 1.9.1 | preprocessing pipeline, 5 models, cross-validation, metrics |
| joblib | 1.6.0 | saving/loading the trained model |
| matplotlib | 3.11.2 | EDA charts and model diagnostic figures |
| PyMySQL | 1.1+ | loading the CSV into MySQL and running the 12 queries |
| Plotly | 7.2.0 | interactive charts in the Dash dashboard |
| Dash | 3.4.0 | the Python dashboard (`python dashboard/app.py`) |
| FastAPI + Uvicorn | 0.115+ / 0.30+ | the optional prediction API |
| Pydantic | 2.7+ | request validation in the API |
| MySQL | 8.0.16 or newer | the relational database (Task 1) |
| Docker + Docker Compose | optional | practice MySQL server and API image |
| GitHub | — | hosting the code, presentation and infographic |

The stand-alone `dashboard/noshow_dashboard.html` needs only a browser.

---

### The MySQL database (Task 1)

The project's database is **MySQL 8.0.16 or newer** (older versions silently ignore `CHECK` rules). Only steps 1–2
of the pipeline use it; cleaning, models, dashboard and API read CSV files.

```bash
python scripts/load_db.py         # builds database "noshow" from the raw CSV and checks 110,527 rows / 20.2 %
python scripts/run_queries.py     # runs sql/queries.sql, writes outputs/query_results/*.csv
```

* The password is read from the environment variable `MYSQL_PASSWORD` and is deliberately not a command-line option.
* Another server: `--host`, `--port`, `--user`, `--database` (or `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_DATABASE`).
* `docker-compose.yml` starts a practice server whose root password is `noshow-pass`: **for local practice only**.

---

## 5. The dashboard

`dashboard/noshow_dashboard.html` shows, for **all appointments or any of 14 segments** (a gender, an age group, scholarship, SMS, same-day booking, earlier no-show ...). Each section opens in its own tab from the sticky tab bar, so the page stays short; the **Show** segment selector applies to the four data tabs (Trends, Patients, Neighbourhoods, Predictions). The default tab is **Model evaluation** (same for every segment):

* **KPIs** — appointments, no-show rate with its 95 % range, same-day share, high-risk share, no-shows caught
* **Trends** — weekly no-show rate and volume, and the rate by weekday
* **Patient and appointment characteristics** — age, waiting time, risk factors, SMS (compared fairly), earlier no-shows
* **Neighbourhoods** — bar charts (the data has no coordinates, so no map); neighbourhood = clinic location
* **Prediction results** — real no-show rate by risk tier and score group, score distribution, model comparison, fairness check
* **Model evaluation** — held-out test-set accuracy, precision, recall, F1, ROC-AUC, PR-AUC and the confusion matrix (model-level, same for every segment)
* **Risk calculator** — the form starts filled with a real sample appointment (`Fill data` cycles through a few low/medium/high-risk ones); change anything, press **Submit**, and a prediction report shows the risk score, tier, suggested action and warnings from the same saved Random Forest. It runs offline inside the page (the fitted trees are embedded when the dashboard is built), so it works from the local file with no server
* a **Responsible use** box and a *Table view* button under every chart

`dashboard/noshow_dashboard_sample200.html` is the same dashboard built from the **200-row sample** (`sample_200.csv`), with a warning banner: its percentages are noisy and only show the layout.

**Plotly/Dash version** (same numbers, built from the same `dashboard/core.py`):

```bash
python dashboard/app.py            # all rows
python dashboard/app.py --sample   # the 200-row sample
# open http://127.0.0.1:8050 and stop with Ctrl+C
```

Rebuild the HTML files after retraining: `python scripts/build_dashboard.py`.

---

## 6. Optional: prediction API and Docker

The API returns a **risk tier** (Low / Medium / High), a ranking score, a suggested action and the use policy — never "this patient will not come". It rejects unknown fields (so identifiers cannot be sent by accident) and out-of-range values, and it stores nothing.

```bash
python scripts/export_model_card.py      # once, after training (the pipeline already does this)
uvicorn api.main:app --reload            # then open http://127.0.0.1:8000/docs
```

Docker (after the pipeline has created `outputs/model/`):

```bash
docker build -t noshow-api .
docker run --rm -p 8000:8000 noshow-api
```

The API needs the **exact** scikit-learn version the model was trained with (pinned in `requirements-api.txt`); a saved model can behave differently under another version.

---

## 7. Getting the data

1. Download *Medical Appointment No Shows* from Kaggle (search for the title; the file is `KaggleV2-May-2016.csv`).
2. Save it as `data/raw/KaggleV2-May-2016.csv`.

The raw file is excluded from the repository (`.gitignore`) because it is not ours to redistribute; everything else is rebuilt from it by `python run_pipeline.py` (a MySQL server is needed for steps 1–2; use `--skip-db` without one).

---

## 8. Key results (details in `docs/report.md`)

* Strongest signal: **waiting time** between booking and visit (same day 4.6 % missed, 15+ days ahead about 33 %).
* Best model: **Random Forest**, ROC-AUC **0.744** and PR-AUC **0.379** on 22,102 unseen appointments (guessing: 0.500 and 0.202). The four real models are practically tied, and waiting time alone already gives ROC-AUC 0.707.
* The **riskiest 20 %** of appointments contain about 39 % of all no-shows; about 39 % of them really miss (average 20.2 %).
* **Fairness:** gender is balanced; with one cut-off for everyone, 13–34-year-olds are flagged far more often than people over 50. Not fixed in this version.

---

## 9. What was and was not tested

**Tested**

* **All 43 automatic checks can pass** (`python -m unittest discover tests`): 39 checks of the SQL files and the CSV-parsing helpers, cleaning rules and the leak-free `prev_no_shows`, the 200-row sample, the model metrics and predictions, the dashboard numbers and chart specs, the API logic, and the numbers in `docs/report.md`; plus **4 live database checks** (the loaded database, the CHECK rules refusing bad rows, and the 12 queries returning the promised totals). The database group is skipped, not failed, when the database has not been built (see below).
* **The stand-alone HTML dashboard** was opened in a real browser (Chromium): no console errors, all 15 views redraw with their charts, and it fits a phone-width screen. The embedded risk calculator gave the same scores as scikit-learn's `predict_proba` for the checked appointments, including warnings for unseen neighbourhoods, long lead times and Saturday.
* **The Dash app and the FastAPI service were started and used over HTTP on 8 December 2026** (Plotly 7.2.0, Dash 3.4.0, uvicorn): all 15 Dash segments rendered, `/health`, `/model-info` and `/predict` answered, and identifier fields were rejected.
* The model was checked for **leakage** with a shuffled-label control (ROC-AUC 0.498, as it should be).
* A **from-scratch rebuild** (`python run_pipeline.py` in a clean copy of the repository containing only the code and the raw CSV) was run and compared with the committed results: the cleaned data, all 12 query results, every model metric, the model card, the fairness tables and both dashboards matched.

**Databases used for the test run (8 December 2026)**

* **The whole MySQL path** (`sql/schema.sql`, `scripts/load_db.py`, `scripts/run_queries.py`) was executed against a real MySQL-compatible server: **MariaDB 10.4.32**, the server bundled with XAMPP (Oracle MySQL 8 itself was not installed on that machine). All 110,527 rows loaded, the 20.2 % check passed, the CHECK rules refused the bad test rows, and all 12 queries returned the promised totals. The SQL is written for MySQL 8.0.16+; on a machine with Oracle MySQL, run the same two commands once.

**Still NOT run here:** the **Docker image** was never built (no Docker on this machine); the notebook was executed by `scripts/build_notebook.py`, not by the Jupyter application.

**Known open issue:** the age gap in who gets flagged (report, section 6.3) is documented but not corrected.

---

## 10. Troubleshooting

| You see | Do this |
|---|---|
| `Put the Kaggle file here first: data/raw/...` | Follow [Getting the data](#getting-the-data). |
| `The 'pymysql' library is missing` / `could not connect to MySQL` | `pip install -r requirements.txt`; start a server (`docker compose up -d`, wait ~20 s) and set `MYSQL_PASSWORD`. Without MySQL: `python run_pipeline.py --skip-db`. |
| `ModuleNotFoundError: No module named 'pandas'` (or another name) | Run `pip install -r requirements.txt`. |
| `Dash is not installed` | `pip install -r requirements.txt`, or just open the `.html` dashboard. |
| A test says *skipped ... run python run_pipeline.py first* | Run the pipeline; skipped is not failed. |
| The model file will not load / odd warnings about versions | Install the scikit-learn version in `requirements-api.txt`, or retrain with `python run_pipeline.py`. |
| The dashboard HTML is out of date after retraining | `python scripts/build_dashboard.py`. |
| Results differ slightly from the report on your computer | Different library versions can change the last decimals; the tests tell you if something important changed. |

---

## 11. Honest scope

Six weeks of data from one region in 2016, no appointment type, neighbourhood = clinic location, associations rather than proven causes, moderate model accuracy, and an unresolved age-fairness gap. This is a learning and prototype project, not a validated clinical tool. The full list is in `docs/report.md`, section 7.
