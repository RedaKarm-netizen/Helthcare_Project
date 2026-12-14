"""Checks for the whole project: python -m unittest discover tests

Skipped (not failed) when a required file or the MySQL server is missing.
"""

import json
import re
import sys
import types
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

RAW_ROWS, RAW_NO_SHOWS, CLEAN_ROWS = 110_527, 22_319, 110_516      # the numbers promised to every task


def need(*paths):
    """Skip a test class when its input files are missing."""
    missing = [str(p.relative_to(ROOT)) for p in paths if not p.exists()]
    if missing:
        raise unittest.SkipTest(f"missing {', '.join(missing)} - run  python run_pipeline.py  first")


# The project's main database is MySQL. Two groups of checks:
#   TestDatabaseFiles - need NO server: they check the SQL files, the CSV parsing helpers and
#   TestMySqlLive     - need a running MySQL server with the loaded database (python scripts/load_db.py);
sys.path.insert(0, str(ROOT / "scripts"))
EXPECTED_QUERIES = ["q01_overall_kpis", "q02_noshow_by_age_group", "q03_noshow_by_neighbourhood", "q04_noshow_by_weekday",
                    "q05_noshow_by_sms", "q06_noshow_by_chronic_condition", "q07_weekly_trend", "q08_noshow_by_lead_time",
                    "q09_noshow_by_gender", "q10_noshow_by_scholarship", "q11_noshow_by_prior_history",
                    "q12_data_quality_checks"]


class TestDatabaseFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import db_common, load_db, run_queries
        cls.db_common, cls.load_db, cls.run_queries = db_common, load_db, run_queries
        cls.schema_text = (ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")
        cls.queries = run_queries.split_queries((ROOT / "sql" / "queries.sql").read_text(encoding="utf-8"))

    def test_schema_has_the_four_tables_the_index_and_the_view(self):
        statements = self.db_common.split_statements(self.schema_text)
        starts = [" ".join(st.split()[:3]).upper() for st in statements]
        self.assertEqual(sum(x.startswith("DROP") for x in starts), 5)
        self.assertEqual(sum(x.startswith("CREATE TABLE") for x in starts), 4)
        for table in ("patients", "locations", "appointments", "patient_conditions"):
            self.assertTrue(any(st.startswith(f"CREATE TABLE {table}") for st in statements), table)
        self.assertTrue(any(st.startswith("CREATE VIEW v_appointments_full") for st in statements))
        self.assertEqual(len(statements), 11)        # 5 drops, 4 tables, 1 index, 1 view

    def test_schema_keeps_the_rules_of_the_original_design(self):
        for rule in ("gender IN ('F', 'M')", "age IS NULL OR (age >= 0 AND age <= 120)", "no_show IN (0, 1)",
                     "scholarship IN (0, 1)", "sms_received IN (0, 1)", "handicap_level BETWEEN 0 AND 4",
                     "FOREIGN KEY (patient_id)", "FOREIGN KEY (location_id)", "ENGINE=InnoDB"):
            self.assertIn(rule, self.schema_text)

    def test_all_twelve_queries_exist_and_use_only_mysql_syntax(self):
        self.assertEqual(list(self.queries), EXPECTED_QUERIES)
        for name, sql in self.queries.items():
            self.assertTrue(sql.rstrip().endswith(";"), name)
            self.assertNotRegex(sql, r"(?i)strftime|julianday|pragma|autoincrement|'weekday 0'", name)
            self.assertNotIn("%", sql, f"{name}: a percent sign would be misread by the MySQL driver")
            self.assertNotRegex(sql, r"(?i)\bAS\s+condition\b", f"{name}: CONDITION is reserved in MySQL")
            if "FROM (" in sql:
                self.assertIn(") AS t", sql, f"{name}: a subquery in FROM needs an alias")

    def test_split_statements_ignores_comments_and_semicolons_inside_them(self):
        sql = "-- a comment; with a semicolon\nSELECT 1; -- trailing; comment\n\nSELECT 2;\n-- end"
        self.assertEqual(self.db_common.split_statements(sql), ["SELECT 1", "SELECT 2"])

    def test_csv_parsing_helpers(self):
        p = self.load_db
        self.assertEqual(p.parse_patient_id("9377952927E-5"), "93779.52927")
        self.assertEqual(p.parse_patient_id("29872499824296"), "29872499824296")
        self.assertEqual(p.parse_timestamp("2016-04-29T18:38:08Z"), "2016-04-29 18:38:08")
        self.assertEqual(p.parse_date("2016-04-29T00:00:00Z"), "2016-04-29")
        self.assertEqual((p.parse_no_show("Yes"), p.parse_no_show("No")), (1, 0))
        problems = []
        self.assertIsNone(p.parse_age("-1", 7, problems))
        self.assertEqual(p.parse_age("62", 8, problems), 62)
        self.assertEqual(len(problems), 1)
        with self.assertRaises(ValueError):
            p.parse_no_show("Maybe")

    def test_the_password_is_never_a_command_line_option(self):
        import argparse
        parser = argparse.ArgumentParser()
        self.db_common.add_connection_args(parser)
        options = {o for a in parser._actions for o in a.option_strings}
        self.assertFalse({"--password", "-p", "--pass"} & options)

    def test_pipeline_runs_the_database_steps_first_and_can_skip_them(self):
        import run_pipeline
        scripts = [cmd[0] for _, cmd, _ in run_pipeline.STEPS]
        self.assertEqual(scripts[:2], ["scripts/load_db.py", "scripts/run_queries.py"])
        self.assertEqual(set(run_pipeline.DB_SCRIPTS), set(scripts[:2]))
        self.assertIn("--skip-db", (ROOT / "run_pipeline.py").read_text(encoding="utf-8"))
        self.assertIn("pymysql", (ROOT / "requirements.txt").read_text(encoding="utf-8"))


def mysql_connection():
    """A connection to the project's MySQL database, or a skipped test when there is none."""
    try:
        import argparse
        import db_common
        import pymysql
    except ImportError:
        raise unittest.SkipTest("pymysql is not installed (pip install -r requirements.txt)")
    parser = argparse.ArgumentParser()
    db_common.add_connection_args(parser)
    args = parser.parse_args([])
    try:
        return pymysql.connect(host=args.host, port=args.port, user=args.user, database=args.database,
                               password=__import__("os").environ.get("MYSQL_PASSWORD", ""), charset="utf8mb4",
                               connect_timeout=3)
    except pymysql.MySQLError as e:
        raise unittest.SkipTest(f"no MySQL database reachable ({e.args[-1] if e.args else e}) - start one and run python scripts/load_db.py")


class TestMySqlLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = mysql_connection()
        with cls.db.cursor() as cur:
            cur.execute("SHOW TABLES LIKE 'appointments'")
            if not cur.fetchone():
                cls.db.close()
                raise unittest.SkipTest("the database is empty - run  python scripts/load_db.py  first")

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def q(self, sql):
        with self.db.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    def test_total_appointments_and_no_show_rate_match_task_2(self):
        self.assertEqual(self.q("SELECT COUNT(*) FROM appointments"), RAW_ROWS)
        self.assertEqual(int(self.q("SELECT SUM(no_show) FROM appointments")), RAW_NO_SHOWS)
        self.assertEqual(round(100 * RAW_NO_SHOWS / RAW_ROWS, 1), 20.2)

    def test_four_tables_with_expected_sizes(self):
        self.assertEqual(self.q("SELECT COUNT(*) FROM patients"), 62_299)
        self.assertEqual(self.q("SELECT COUNT(*) FROM locations"), 81)
        self.assertEqual(self.q("SELECT COUNT(*) FROM patient_conditions"), RAW_ROWS)
        self.assertEqual(self.q("SELECT COUNT(*) FROM v_appointments_full"), RAW_ROWS)

    def test_no_orphan_rows(self):
        self.assertEqual(self.q("SELECT COUNT(*) FROM appointments a LEFT JOIN patients p ON p.patient_id = a.patient_id "
                                "WHERE p.patient_id IS NULL"), 0)
        self.assertEqual(self.q("SELECT COUNT(*) FROM appointments a LEFT JOIN locations l ON l.location_id = a.location_id "
                                "WHERE l.location_id IS NULL"), 0)

    def test_schema_constraints_reject_bad_rows(self):
        import pymysql
        location = self.q("SELECT MIN(location_id) FROM locations")
        good = ("INSERT INTO appointments VALUES (900000001,'ZZ-TEST',{loc},'2016-05-01 10:00:00','2016-05-02',{age},0,0,{ns})")
        bad = {"negative age": good.format(loc=location, age=-5, ns=0).replace("900000001", "900000002"),
               "age above 120": good.format(loc=location, age=130, ns=0).replace("900000001", "900000003"),
               "no_show = 2": good.format(loc=location, age=30, ns=2).replace("900000001", "900000004"),
               "unknown patient": good.replace("'ZZ-TEST'", "'NOPE'").format(loc=location, age=30, ns=0).replace("900000001", "900000005"),
               "unknown gender": "INSERT INTO patients VALUES ('ZZ-TEST-2', 'Z')"}
        try:
            with self.db.cursor() as cur:
                cur.execute("INSERT INTO patients VALUES ('ZZ-TEST', 'F')")
                cur.execute(good.format(loc=location, age=30, ns=0))          # a valid row works (the control)
                for name, sql in bad.items():
                    with self.subTest(name), self.assertRaises(pymysql.MySQLError):
                        cur.execute(sql)
        finally:
            self.db.rollback()                                                 # the real data is never changed
        self.assertEqual(self.q("SELECT COUNT(*) FROM appointments WHERE appointment_id >= 900000000"), 0)


class TestCleaning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = ROOT / "data" / "processed"
        need(d / "clean_appointments.csv", d / "sample_200.csv", ROOT / "outputs" / "cleaning_log.json")
        cls.df = pd.read_csv(d / "clean_appointments.csv", dtype={"patient_id": str}, parse_dates=["appointment_date", "scheduled_at"])
        cls.sample = pd.read_csv(d / "sample_200.csv", dtype={"patient_id": str})
        cls.log = json.loads((ROOT / "outputs" / "cleaning_log.json").read_text(encoding="utf-8"))

    def test_row_reconciliation_with_task_1(self):
        self.assertEqual(self.log["raw_rows"], RAW_ROWS)
        self.assertEqual(len(self.df), CLEAN_ROWS)
        self.assertEqual(self.log["raw_rows"] - len(self.df), 11)          # 5 pre-booking + 1 negative age + 5 age 115
        self.assertEqual(round(100 * self.df["no_show"].mean(), 1), 20.2)  # rate unchanged by cleaning

    def test_column_names_are_snake_case_and_spelling_fixed(self):
        for c in self.df.columns:
            self.assertRegex(c, r"^[a-z][a-z0-9_]*$")
        for wrong in ("Hipertension", "Handcap", "No-show"):
            self.assertNotIn(wrong, self.df.columns)
        for right in ("hypertension", "handicap", "no_show", "lead_days", "appointment_weekday", "prev_no_shows", "age_group"):
            self.assertIn(right, self.df.columns)

    def test_values_are_valid(self):
        d = self.df
        self.assertEqual(int(d.isna().sum().sum()), 0)
        self.assertTrue(d["appointment_id"].is_unique)
        self.assertTrue(d["age"].between(0, 110).all())
        self.assertTrue((d["lead_days"] >= 0).all())                       # no appointment before its booking
        self.assertTrue((d["appointment_date"] >= d["scheduled_at"].dt.normalize()).all())
        self.assertEqual(set(d["no_show"].unique()), {0, 1})
        self.assertTrue((d["prev_no_shows"] <= d["prev_appointments"]).all())

    def test_prev_no_shows_has_no_leakage(self):
        """Recompute the history the slow, obvious way for 1,500 random rows: only EARLIER days may count."""
        d = self.df
        by_patient = {p: g for p, g in d.groupby("patient_id")}
        for i in np.random.default_rng(0).choice(len(d), 1500, replace=False):
            r = d.iloc[i]
            hist = by_patient[r["patient_id"]]
            hist = hist[hist["appointment_date"] < r["appointment_date"]]
            self.assertEqual((len(hist), int(hist["no_show"].sum())), (r["prev_appointments"], r["prev_no_shows"]), f"row {i}")
        first = d.sort_values("appointment_date").groupby("patient_id").head(1)
        self.assertTrue((first["prev_appointments"] == 0).all())

    def test_sample_200_is_real_rows_of_the_clean_file(self):
        s = self.sample
        self.assertEqual(len(s), 200)
        self.assertEqual(int(s["no_show"].sum()), 40)
        self.assertTrue(s["appointment_id"].is_unique)
        merged = s.merge(self.df, on="appointment_id", suffixes=("", "_full"))
        self.assertEqual(len(merged), 200)                                  # every sample row exists in the full file
        for col in ("no_show", "prev_no_shows", "age", "lead_days"):
            self.assertTrue((merged[col] == merged[col + "_full"]).all(), col)
        self.assertEqual(list(s.columns), list(self.df.columns))


class TestModelOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m = ROOT / "outputs" / "model"
        need(m / "predictions.csv", m / "model_metrics.json", m / "model.joblib", ROOT / "data" / "processed" / "clean_appointments.csv")
        cls.pred = pd.read_csv(m / "predictions.csv")
        cls.metrics = json.loads((m / "model_metrics.json").read_text(encoding="utf-8"))
        cls.df = pd.read_csv(ROOT / "data" / "processed" / "clean_appointments.csv", dtype={"patient_id": str})

    def test_predictions_cover_every_clean_row_once(self):
        self.assertEqual(len(self.pred), CLEAN_ROWS)
        self.assertTrue(self.pred["appointment_id"].is_unique)
        self.assertEqual(set(self.pred["appointment_id"]), set(self.df["appointment_id"]))
        self.assertTrue(self.pred["risk_score"].between(0, 1).all())
        merged = self.pred.merge(self.df[["appointment_id", "no_show"]], on="appointment_id")
        self.assertTrue((merged["actual_no_show"] == merged["no_show"]).all())

    def test_risk_tiers_are_50_30_20_percent(self):
        share = self.pred["risk_tier"].value_counts(normalize=True)
        for tier, want in (("Low", 0.5), ("Medium", 0.3), ("High", 0.2)):
            self.assertAlmostEqual(share[tier], want, delta=0.005)

    def test_higher_tier_means_higher_real_no_show_rate(self):
        r = self.pred.groupby("risk_tier")["actual_no_show"].mean()
        self.assertLess(r["Low"], r["Medium"])
        self.assertLess(r["Medium"], r["High"])

    def test_reported_metrics_match_a_recalculation(self):
        from sklearn.metrics import average_precision_score, roc_auc_score
        t = self.pred[self.pred["is_headline_test"] == 1]
        best = self.metrics["models"][self.metrics["best_model"]]
        self.assertEqual(len(t), self.metrics["split"]["test_rows"])
        self.assertAlmostEqual(roc_auc_score(t["actual_no_show"], t["risk_score"]), best["roc_auc"], places=3)
        self.assertAlmostEqual(average_precision_score(t["actual_no_show"], t["risk_score"]), best["pr_auc"], places=3)

    def test_identifiers_are_not_model_inputs(self):
        feats = set(self.metrics["features"]["numeric"] + self.metrics["features"]["categorical"])
        for banned in ("patient_id", "appointment_id", "no_show", "scheduled_at", "appointment_date"):
            self.assertNotIn(banned, feats)
        for banned in ("patient_id", "appointment_id"):
            self.assertIn(banned, self.metrics["features"]["excluded"])

    def test_split_is_patient_grouped_and_stratified(self):
        from sklearn.model_selection import StratifiedGroupKFold
        seed = self.metrics["seed"]
        tr, te = next(iter(StratifiedGroupKFold(5, shuffle=True, random_state=seed).split(self.df, self.df["no_show"], self.df["patient_id"])))
        self.assertEqual(len(set(self.df["patient_id"].iloc[tr]) & set(self.df["patient_id"].iloc[te])), 0)   # nobody in both
        self.assertAlmostEqual(self.df["no_show"].iloc[tr].mean(), self.df["no_show"].iloc[te].mean(), delta=0.005)
        test_ids = set(self.pred.loc[self.pred["is_headline_test"] == 1, "appointment_id"])
        self.assertEqual(test_ids, set(self.df["appointment_id"].iloc[te]))

    def test_all_four_models_and_a_baseline_were_compared(self):
        names = set(self.metrics["models"])
        for n in ("Logistic Regression", "Decision Tree", "Random Forest", "Linear SVM", "Baseline (lead time only)"):
            self.assertIn(n, names)
        for r in self.metrics["models"].values():
            for k in ("precision", "recall", "f1", "roc_auc", "pr_auc", "confusion_matrix"):
                self.assertIn(k, r)


class TestDashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(ROOT / "dashboard" / "noshow_dashboard.html", ROOT / "dashboard" / "noshow_dashboard_sample200.html",
             ROOT / "data" / "processed" / "clean_appointments.csv", ROOT / "outputs" / "model" / "model_metrics.json")

        def payload(name):
            text = (ROOT / "dashboard" / name).read_text(encoding="utf-8")
            return json.loads(re.search(r"window\.DASH = (\{.*?\});\s*</script>", text, re.S).group(1).replace("<\\/", "</"))
        cls.full, cls.sample = payload("noshow_dashboard.html"), payload("noshow_dashboard_sample200.html")
        cls.df = pd.read_csv(ROOT / "data" / "processed" / "clean_appointments.csv")
        cls.metrics = json.loads((ROOT / "outputs" / "model" / "model_metrics.json").read_text(encoding="utf-8"))

    def test_headline_numbers_match_the_data(self):
        self.assertEqual(self.full["meta"]["rows"], CLEAN_ROWS)
        self.assertEqual(self.full["meta"]["overall_rate"], round(100 * self.df["no_show"].mean(), 2))
        best = self.metrics["models"][self.metrics["best_model"]]
        self.assertEqual(self.full["meta"]["test_roc_auc"], round(best["roc_auc"], 3))
        self.assertEqual(self.full["meta"]["test_pr_auc"], round(best["pr_auc"], 3))

    def test_evaluation_block_matches_model_metrics(self):
        best = self.metrics["models"][self.metrics["best_model"]]
        for payload in (self.full, self.sample):
            ev = payload["evaluation"]
            labels = {t["label"]: t["value"] for t in ev["tiles"]}
            self.assertEqual(labels["Accuracy"], f"{100 * best['accuracy']:.1f}%")
            self.assertEqual(labels["Precision"], f"{100 * best['precision']:.1f}%")
            self.assertEqual(labels["Recall"], f"{100 * best['recall']:.1f}%")
            self.assertEqual(labels["F1 score"], f"{best['f1']:.3f}")
            self.assertEqual(labels["ROC-AUC"], f"{best['roc_auc']:.3f}")
            self.assertEqual(labels["PR-AUC"], f"{best['pr_auc']:.3f}")
            cm = best["confusion_matrix"]
            cells = [c for r in ev["confusion"]["rows"] for c in r["cells"]]
            self.assertEqual([c["value"] for c in cells],
                             [f"{cm['tp']:,}", f"{cm['fn']:,}", f"{cm['fp']:,}", f"{cm['tn']:,}"])

    def test_web_model_payload_matches_saved_model(self):
        import base64
        card = json.loads((ROOT / "outputs" / "model" / "model_card.json").read_text(encoding="utf-8"))
        for payload in (self.full, self.sample):
            wm = payload["model_web"]
            self.assertEqual(wm["n_trees"], 200)
            self.assertEqual(wm["n_features"], 95)
            self.assertEqual(wm["n_nodes"], wm["forest"]["offsets"][-1])
            self.assertEqual(len(wm["forest"]["offsets"]), wm["n_trees"] + 1)
            self.assertEqual(wm["tier_cutoffs"], card["tier_cutoffs"])
            self.assertEqual(len(base64.b64decode(wm["forest"]["b64"])), 15 * wm["n_nodes"] + (wm["n_nodes"] % 2))
            self.assertGreaterEqual(len(wm["examples"]), 1)
            self.assertTrue({"age", "gender", "neighbourhood", "lead_days", "appointment_weekday"} <= set(wm["examples"][0]))

    def test_web_model_scores_match_sklearn_pipeline(self):
        import warnings
        import joblib
        sys.path.insert(0, str(ROOT / "dashboard"))
        import core
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            bundle = joblib.load(ROOT / "outputs" / "model" / "model.joblib")
            rows = self.df.sample(8, random_state=7)
            X = pd.DataFrame({
                "age": rows["age"], "gender": rows["gender"], "neighbourhood": rows["neighbourhood"],
                "appointment_weekday": rows["appointment_weekday"], "lead_days": rows["lead_days"],
                "prev_appointments": rows["prev_appointments"], "prev_no_shows": rows["prev_no_shows"],
                "handicap": rows["handicap"], "scholarship": rows["scholarship"],
                "hypertension": rows["hypertension"], "diabetes": rows["diabetes"],
                "alcoholism": rows["alcoholism"], "sms_received": rows["sms_received"]})
            X["is_same_day"] = (X["lead_days"] == 0).astype(int)
            X["age_group"] = pd.cut(X["age"], bins=[-1, 12, 17, 34, 49, 64, 200],
                                    labels=["0-12", "13-17", "18-34", "35-49", "50-64", "65+"]).astype(str)
            X["neighbourhood"] = X["neighbourhood"].str.strip().str.upper()
            probs = bundle["pipeline"].predict_proba(X[bundle["features"]])[:, 1]
        fields = ["age", "gender", "neighbourhood", "appointment_weekday", "lead_days", "prev_appointments",
                  "prev_no_shows", "handicap", "scholarship", "hypertension", "diabetes", "alcoholism", "sms_received"]
        wm = self.full["model_web"]
        for (_, r), p in zip(rows.iterrows(), probs):
            item = {k: r[k] for k in fields}
            item["neighbourhood"] = str(item["neighbourhood"]).strip().upper()
            out = core.score_web_model(wm, item)
            self.assertEqual(out["risk_score"], round(float(p), 4))
            self.assertIn(out["risk_tier"], ("Low", "Medium", "High"))

    def test_web_model_warns_on_unseen_neighbourhood_long_lead_and_saturday(self):
        sys.path.insert(0, str(ROOT / "dashboard"))
        import core
        item = {"age": 40, "gender": "F", "neighbourhood": "NOWHERE", "appointment_weekday": "Saturday",
                "lead_days": 300, "prev_appointments": 0, "prev_no_shows": 0, "handicap": 0, "scholarship": 0,
                "hypertension": 0, "diabetes": 0, "alcoholism": 0, "sms_received": 0}
        out = core.score_web_model(self.full["model_web"], item)
        self.assertEqual(len(out["warnings"]), 3)

    def test_age_chart_matches_pandas(self):
        chart = next(c for c in self.full["views"]["All appointments"]["sections"]["patients"] if c["id"] == "age_group")
        want = self.df.groupby("age_group")["no_show"].mean().mul(100)
        for cat, val in zip(chart["categories"], chart["series"][0]["values"]):
            self.assertAlmostEqual(val, want[cat], places=3)

    def test_sample_dashboard_is_built_from_the_200_real_rows(self):
        self.assertEqual(self.sample["meta"]["rows"], 200)
        self.assertTrue(self.sample["meta"]["is_sample"])
        self.assertFalse(self.full["meta"]["is_sample"])

    def test_every_segment_has_all_four_sections(self):
        for payload in (self.full, self.sample):
            self.assertEqual(len(payload["segments"]), 15)
            for seg in payload["segments"]:
                self.assertEqual(set(payload["views"][seg]["sections"]), {"trends", "patients", "places", "predictions"})

    def test_every_chart_converts_to_a_wellformed_plotly_figure(self):
        """Plotly/Dash may not be installed, so check what the Dash app would hand to the browser: every chart spec must
        become a figure that is strict JSON (no NaN) with matching array lengths. (This does not start Dash itself.)"""
        sys.path.insert(0, str(ROOT / "dashboard"))
        import core
        count = 0
        for payload in (self.full, self.sample):
            for seg in payload["segments"]:
                for specs in payload["views"][seg]["sections"].values():
                    for spec in specs:
                        fig = core.to_plotly(spec)
                        json.dumps(fig, allow_nan=False)
                        for tr in fig["data"]:
                            if "x" in tr and "y" in tr:
                                self.assertEqual(len(tr["x"]), len(tr["y"]), f"{seg}/{spec['id']}")
                        self.assertGreater(fig["layout"]["height"], 0)
                        count += 1
        self.assertGreater(count, 400)


class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        need(ROOT / "outputs" / "model" / "model.joblib", ROOT / "outputs" / "model" / "model_card.json")
        cls._fake = False
        try:
            import fastapi  # noqa: F401  (real FastAPI is installed)
        except ImportError:
            # Stand-in for FastAPI so the route functions can still be called directly. It only records the routes.
            fake = types.ModuleType("fastapi")

            class HTTPException(Exception):
                def __init__(self, status_code, detail):
                    self.status_code, self.detail = status_code, detail

            class FastAPI:
                def __init__(self, **kw):
                    self.routes = {}

                def _route(self, method, path):
                    def deco(fn):
                        self.routes[(method, path)] = fn
                        return fn
                    return deco

                def get(self, path, **kw):
                    return self._route("GET", path)

                def post(self, path, **kw):
                    return self._route("POST", path)
            fake.FastAPI, fake.HTTPException = FastAPI, HTTPException
            sys.modules["fastapi"] = fake
            cls._fake = True
        from api import main, schemas, service
        cls.main, cls.schemas, cls.service = main, schemas, service
        cls.svc = service.ModelService.from_dir(ROOT / "outputs" / "model")

    @classmethod
    def tearDownClass(cls):
        if cls._fake:
            for name in [n for n in sys.modules if n == "fastapi" or n.startswith("api.") or n == "api"]:
                del sys.modules[name]

    def test_valid_example_is_accepted_and_scored(self):
        item = self.schemas.AppointmentIn(**self.schemas.EXAMPLE)
        out = self.svc.predict([item.model_dump()])[0]
        self.assertIn(out["risk_tier"], ("Low", "Medium", "High"))
        self.assertIs(out["score_is_probability"], False)
        self.assertIn("never", out["use_policy"].lower())
        self.assertNotIn("will not attend", json.dumps(out).lower())       # never a verdict about one patient

    def test_identifiers_and_nonsense_are_rejected(self):
        from pydantic import ValidationError
        ex = self.schemas.EXAMPLE
        for name, bad in {"patient id": {**ex, "patient_id": "123"}, "name": {**ex, "name": "A"}, "negative age": {**ex, "age": -1},
                          "age 120": {**ex, "age": 120}, "flag 2": {**ex, "sms_received": 2}, "Sunday": {**ex, "appointment_weekday": "Sunday"},
                          "history": {**ex, "prev_appointments": 0, "prev_no_shows": 2}}.items():
            with self.subTest(name), self.assertRaises(ValidationError):
                self.schemas.AppointmentIn(**bad)
        with self.assertRaises(ValidationError):
            self.schemas.BatchIn(appointments=[ex] * 101)

    def test_sensible_ordering_and_tiers(self):
        ex = self.schemas.EXAMPLE
        risky = {**ex, "age": 19, "lead_days": 40, "prev_appointments": 3, "prev_no_shows": 2, "sms_received": 0}
        safe = {**ex, "age": 70, "lead_days": 0, "prev_appointments": 0, "prev_no_shows": 0, "scholarship": 0, "hypertension": 1, "gender": "F"}
        r, s = self.svc.predict([risky, safe])
        self.assertGreater(r["risk_score"], s["risk_score"])
        self.assertEqual((r["risk_tier"], s["risk_tier"]), ("High", "Low"))

    def test_batch_gives_same_scores_as_single_calls(self):
        ex = self.schemas.EXAMPLE
        items = [ex, {**ex, "age": 55, "lead_days": 0}, {**ex, "neighbourhood": "  maruípe "}]
        batch = [r["risk_score"] for r in self.svc.predict(items)]
        single = [self.svc.predict([i])[0]["risk_score"] for i in items]
        self.assertEqual(batch, single)

    def test_warnings_for_unfamiliar_input(self):
        ex = self.schemas.EXAMPLE
        out = self.svc.predict([{**ex, "neighbourhood": "ATLANTIS"}, {**ex, "lead_days": 300}, ex])
        self.assertTrue(any("neighbourhood" in w.lower() for w in out[0]["warnings"]))
        self.assertTrue(any("lead time" in w.lower() for w in out[1]["warnings"]))
        self.assertEqual(out[2]["warnings"], [])

    def test_card_cutoffs_reproduce_the_tiers_in_predictions_csv(self):
        p = ROOT / "outputs" / "model" / "predictions.csv"
        if not p.exists():
            self.skipTest("predictions.csv missing")
        pred = pd.read_csv(p)
        got = pred["risk_score"].map(self.svc.tier_of)
        self.assertGreaterEqual((got == pred["risk_tier"]).mean(), 0.999)

    def test_routes_exist_and_missing_model_gives_503(self):
        routes = {k for k in getattr(self.main.app, "routes", {}) if isinstance(k, tuple)} if self._fake else None
        if routes is not None:
            self.assertEqual(routes, {("GET", "/health"), ("GET", "/model-info"), ("POST", "/predict"), ("POST", "/predict-batch")})
        out = self.main.predict(self.schemas.AppointmentIn(**self.schemas.EXAMPLE))
        self.assertIn(out["risk_tier"], ("Low", "Medium", "High"))
        self.assertEqual(self.main.predict_batch(self.schemas.BatchIn(appointments=[self.schemas.EXAMPLE] * 2))["count"], 2)
        old_dir = self.main.MODEL_DIR
        try:
            self.main.MODEL_DIR = Path("/does/not/exist")
            self.main.get_service.cache_clear()
            with self.assertRaises(Exception) as ctx:
                self.main.health()
            self.assertEqual(getattr(ctx.exception, "status_code", None), 503)
        finally:
            self.main.MODEL_DIR = old_dir
            self.main.get_service.cache_clear()

    def test_docker_files_exist_and_are_not_excluded(self):
        """The Dockerfile COPYs these paths; .dockerignore must not remove them (Docker cannot be run in the build environment)."""
        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        ignore = [l.strip() for l in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
        copied = re.findall(r"^COPY\s+(.+?)\s+\S+\s*$", dockerfile, re.M)
        sources = [s for line in copied for s in line.split()]
        self.assertTrue(sources)
        import fnmatch
        for s in sources:
            self.assertTrue((ROOT / s).exists(), f"Dockerfile copies {s} but it does not exist")
            for pat in ignore:
                self.assertFalse(fnmatch.fnmatch(s, pat.rstrip("/")) or s == pat.rstrip("/"), f".dockerignore excludes {s} (pattern {pat})")
        self.assertIn("scikit-learn==", (ROOT / "requirements-api.txt").read_text(encoding="utf-8"))


class TestReportAndReadme(unittest.TestCase):
    """The report quotes many numbers. These tests compare them with the real result files, so that after a
    re-training the report cannot silently keep old numbers (a failing test tells you which one to update)."""

    @classmethod
    def setUpClass(cls):
        m = ROOT / "outputs" / "model"
        need(ROOT / "docs" / "report.md", ROOT / "README.md", m / "model_metrics.json", m / "model_card.json",
             m / "fairness_metrics_top20.csv")
        cls.report = (ROOT / "docs" / "report.md").read_text(encoding="utf-8")
        cls.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        cls.metrics = json.loads((m / "model_metrics.json").read_text(encoding="utf-8"))
        cls.card = json.loads((m / "model_card.json").read_text(encoding="utf-8"))
        cls.fair = pd.read_csv(m / "fairness_metrics_top20.csv")

    def test_required_sections_exist(self):
        for heading in ("## 6. Responsible use", "## 7. Limitations"):
            self.assertIn(heading, self.report)
        self.assertIn("## 9. What was and was not tested", self.readme)
        for phrase in ("appointment type", "six weeks", "Appointment types"):
            self.assertIn(phrase, self.report)

    def test_headline_numbers(self):
        for text in ("110,527", "110,516", "22,319", "20.2 %", "62,299", "22,102"):
            self.assertIn(text, self.report)
        self.assertIn(f"{self.metrics['split']['test_rows']:,}", self.report)

    def test_model_table_matches_metrics_json(self):
        for name, r in self.metrics["models"].items():
            prefix = name.split(" (")[0]
            # a table row whose FIRST cell starts with the model name (ignoring bold stars)
            line = next((l for l in self.report.splitlines()
                         if l.startswith("|") and l.split("|")[1].replace("*", "").strip().startswith(prefix)), None)
            self.assertIsNotNone(line, name)
            for value in (f"{r['roc_auc']:.3f}", f"{r['pr_auc']:.3f}", f"{100 * r['precision']:.1f} %",
                          f"{100 * r['recall']:.1f} %", f"{r['f1']:.3f}", f"{100 * r['recall_top']:.1f} %"):
                self.assertIn(value, line, f"{name}: {value} not found in the report's model table")

    def test_tier_table_matches_model_card(self):
        for tier, d in self.card["tier_real_no_show_rates"].items():
            self.assertIn(f"{100 * d['real_no_show_rate']:.1f} %", self.report, tier)

    def test_fairness_table_matches_csv(self):
        age = self.fair[self.fair["attribute"] == "age group"]
        for _, r in age.iterrows():
            self.assertIn(f"{100 * r['flagged_share']:.1f} %", self.report, r["group"])
            self.assertIn(f"{100 * r['recall']:.1f} %", self.report, r["group"])

    def test_every_image_link_points_to_an_existing_file(self):
        for doc, base in ((self.report, ROOT / "docs"), (self.readme, ROOT)):
            for target in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", doc):
                self.assertTrue((base / target).resolve().exists(), f"missing image {target}")

    def test_files_named_in_the_readme_exist(self):
        for path in re.findall(r"`((?:docs|sql|scripts|dashboard|notebooks|tests|api)/[A-Za-z0-9_./-]+\.[a-z]+)`", self.readme):
            if "*" in path:
                continue
            self.assertTrue((ROOT / path).exists(), f"README mentions {path} but it does not exist")


if __name__ == "__main__":
    unittest.main(verbosity=2)
