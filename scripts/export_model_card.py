"""Write outputs/model/model_card.json from the trained model and its metrics.

    python scripts/export_model_card.py

One generated source for the numbers used by the API, the dashboard and the report.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "outputs" / "model"
CLEAN_CSV = ROOT / "data" / "processed" / "clean_appointments.csv"

INTENDED_USE = ("Decision support for appointment staff: rank upcoming appointments by risk of being missed so that "
                "reminders or confirmation calls can be prioritised.")
NOT_FOR = [
    "Refusing, delaying or de-prioritising a patient's care, or any decision about a patient's treatment.",
    "Automatic overbooking or cancelling an appointment without a human check.",
    "Judging, scoring or blaming an individual patient or a neighbourhood.",
    "Use with another hospital, region, country or year without re-checking and re-training the model on local data.",
]
LIMITATIONS = [
    "Trained on 6 weeks of appointments (29 Apr - 8 Jun 2016) from one region in Brazil; no seasonal view.",
    "No appointment type (check-up, specialist, ...) is available, although it probably matters.",
    "Neighbourhood is the clinic location, not the patient's home.",
    "The score ranks appointments; it is not a probability and cannot say who will actually miss.",
    "One cut-off flags young people far more often than older people (see fairness_top20_by_age_group).",
]


def main() -> None:
    metrics = json.loads((MODEL_DIR / "model_metrics.json").read_text(encoding="utf-8"))
    bundle = joblib.load(MODEL_DIR / "model.joblib")
    pred = pd.read_csv(MODEL_DIR / "predictions.csv", usecols=["risk_score", "risk_tier", "actual_no_show"])
    fair = pd.read_csv(MODEL_DIR / "fairness_metrics_top20.csv")
    dates = pd.read_csv(CLEAN_CSV, usecols=["appointment_date"])["appointment_date"]

    best = metrics["best_model"]
    m = metrics["models"][best]
    high_cut = float(bundle["high_risk_score_cutoff"])                  # riskiest 20 % (saved when the model was trained)
    medium_cut = float(np.quantile(pred["risk_score"], 0.5))           # riskiest 50 %: same rule as the tiers in predictions.csv

    tier_rates = pred.groupby("risk_tier")["actual_no_show"].agg(share="size", real_no_show_rate="mean")
    tier_rates["share"] = tier_rates["share"] / len(pred)
    age = fair[fair["attribute"] == "age group"].set_index("group")

    card = {
        "model_name": best,
        "trained_on_rows": int(bundle["trained_on_rows"]),
        "data_period": {"from": str(dates.min()), "to": str(dates.max())},
        "overall_no_show_rate": float(metrics["no_show_rate"]),
        "tier_rule": "High = score at or above the 'high' cut-off (riskiest 20% of appointments); "
                     "Medium = at or above the 'medium' cut-off (next 30%); Low = the rest (lowest 50%).",
        "tier_cutoffs": {"high": round(high_cut, 6), "medium": round(medium_cut, 6)},
        "tier_real_no_show_rates": {t: {"share_of_appointments": round(float(r["share"]), 4),
                                        "real_no_show_rate": round(float(r["real_no_show_rate"]), 4)}
                                    for t, r in tier_rates.iterrows()},
        "held_out_test": {"rows": int(metrics["split"]["test_rows"]), "roc_auc": round(m["roc_auc"], 4),
                          "pr_auc": round(m["pr_auc"], 4), "random_guess_roc_auc": 0.5,
                          "random_guess_pr_auc": round(float(metrics["split"]["test_no_show_rate"]), 4),
                          "riskiest_20pct_catches_share_of_no_shows": round(m["recall_top"], 4),
                          "riskiest_20pct_share_that_really_missed": round(m["precision_top"], 4),
                          "riskiest_20pct_lift_vs_random": round(m["lift_top"], 3)},
        "fairness_top20_by_age_group": {g: {"share_flagged_high_risk": round(float(r["flagged_share"]), 4),
                                            "share_of_real_no_shows_caught": round(float(r["recall"]), 4)}
                                        for g, r in age.iterrows()},
        "intended_use": INTENDED_USE,
        "not_for": NOT_FOR,
        "limitations": LIMITATIONS,
        "score_is_probability": False,
        "feature_names": bundle["features"],
        "sklearn_version_used_for_training": bundle["sklearn_version"],
    }
    out = MODEL_DIR / "model_card.json"
    out.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out.relative_to(ROOT)}")
    print(f"  tier cut-offs: High >= {high_cut:.3f}, Medium >= {medium_cut:.3f}")
    print("  tier real no-show rates: " + ", ".join(f"{t} {100 * v['real_no_show_rate']:.1f}%" for t, v in card["tier_real_no_show_rates"].items()))


if __name__ == "__main__":
    main()
