"""Scoring logic for the API, kept apart from the web layer.

Loads model.joblib and model_card.json once, then turns an appointment into a risk tier, score and action.
"""

import json
from pathlib import Path

import joblib
import pandas as pd

# Same age bands as scripts/clean_data.py (keep identical!).
AGE_BINS = [-1, 12, 17, 34, 49, 64, 200]
AGE_LABELS = ["0-12", "13-17", "18-34", "35-49", "50-64", "65+"]
MAX_LEAD_DAYS_SEEN = 179          # longest lead time in the training data
RARE_WEEKDAY = "Saturday"         # only 39 Saturday appointments in the training data

USE_POLICY = ("Decision support only. Use the tier to decide who may get an extra reminder or confirmation call. "
              "Never use it to refuse, delay or de-prioritise care, and do not double-book or cancel a patient on this score alone. "
              "The score ranks appointments; it is not a probability and cannot say who will actually miss.")

ACTIONS = {
    "High": "Consider an extra reminder or a friendly confirmation call. Do not cancel, double-book or reduce care.",
    "Medium": "Standard reminder process.",
    "Low": "No extra action needed.",
}


class ModelService:
    def __init__(self, bundle: dict, card: dict):
        self.pipeline = bundle["pipeline"]
        self.features = list(bundle["features"])
        self.card = card
        self.high_cut = float(card["tier_cutoffs"]["high"])
        self.medium_cut = float(card["tier_cutoffs"]["medium"])
        if not self.medium_cut < self.high_cut:
            raise ValueError("model_card.json: the 'medium' cut-off must be lower than the 'high' cut-off")
        self.known_neighbourhoods = self._neighbourhoods_seen_in_training()

    @classmethod
    def from_dir(cls, model_dir) -> "ModelService":
        model_dir = Path(model_dir)
        for name in ("model.joblib", "model_card.json"):
            if not (model_dir / name).exists():
                raise FileNotFoundError(f"{model_dir / name} not found. Run the pipeline first: python run_pipeline.py "
                                        "(then python scripts/export_model_card.py)")
        bundle = joblib.load(model_dir / "model.joblib")
        card = json.loads((model_dir / "model_card.json").read_text(encoding="utf-8"))
        return cls(bundle, card)
    def _neighbourhoods_seen_in_training(self):
        """The list of neighbourhoods the model's encoder knows (None if it cannot be read)."""
        try:
            prep = self.pipeline.named_steps["prep"]
            onehot = prep.named_transformers_["cat"].named_steps["onehot"]
            cat_cols = [c for c in self.features if c in ("gender", "neighbourhood", "appointment_weekday", "age_group")]
            return {str(v) for v in onehot.categories_[cat_cols.index("neighbourhood")]}
        except Exception:
            return None

    def tier_of(self, score: float) -> str:
        return "High" if score >= self.high_cut else "Medium" if score >= self.medium_cut else "Low"

    def _to_frame(self, items: list[dict]) -> pd.DataFrame:
        df = pd.DataFrame(items)
        df["neighbourhood"] = df["neighbourhood"].str.strip().str.upper()      # training data is upper-case
        df["is_same_day"] = (df["lead_days"] == 0).astype(int)
        df["age_group"] = pd.cut(df["age"], bins=AGE_BINS, labels=AGE_LABELS).astype(str)
        return df[self.features]

    def _warnings(self, item: dict, neighbourhood: str) -> list[str]:
        w = []
        if self.known_neighbourhoods is not None and neighbourhood not in self.known_neighbourhoods:
            w.append("Neighbourhood was not in the training data; it is treated as 'other', so this score is less reliable.")
        if item["lead_days"] > MAX_LEAD_DAYS_SEEN:
            w.append(f"Lead time is longer than any seen in training ({MAX_LEAD_DAYS_SEEN} days); treat the score with extra caution.")
        if item["appointment_weekday"] == RARE_WEEKDAY:
            w.append("Saturday appointments are very rare in the training data (39 of 110,516).")
        return w
    def predict(self, items: list[dict]) -> list[dict]:
        """items: list of dicts with the fields of api.schemas.AppointmentIn. Returns one result per item, same order."""
        frame = self._to_frame(items)
        scores = self.pipeline.predict_proba(frame)[:, 1]
        out = []
        for item, nb, score in zip(items, frame["neighbourhood"], scores):
            tier = self.tier_of(float(score))
            out.append({"risk_tier": tier, "risk_score": round(float(score), 4), "score_is_probability": False,
                        "suggested_action": ACTIONS[tier], "warnings": self._warnings(item, nb), "use_policy": USE_POLICY})
        return out
