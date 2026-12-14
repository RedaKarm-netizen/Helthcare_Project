"""Build the stand-alone HTML dashboard(s).

    python scripts/build_dashboard.py                # both files
    python scripts/build_dashboard.py --sample-only  # 200-row layout test only
"""

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))
import core  # noqa: E402  (our own module in dashboard/core.py)


def build(data_path: Path, out_path: Path, label: str, pred_path: Path, metrics_path: Path, fairness_path: Path,
          model_web: dict | None = None) -> None:
    df = core.load_dashboard_data(data_path, pred_path)
    metrics = core.load_metrics(metrics_path)
    fairness = pd.read_csv(fairness_path)
    source = f"Risk scores come from {pred_path.name}; fairness figures from {fairness_path.name}."
    payload = core.build_dashboard(df, metrics, fairness, label, source, model_web=model_web)

    tpl = (ROOT / "dashboard" / "template.html").read_text(encoding="utf-8")
    css = (ROOT / "dashboard" / "web" / "dashboard.css").read_text(encoding="utf-8")
    js = (ROOT / "dashboard" / "web" / "dashboard.js").read_text(encoding="utf-8")
    # "</" inside JSON could end the <script> tag early, so it is escaped.
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = tpl.replace("/*__CSS__*/", css).replace("/*__DATA__*/", data).replace("/*__JS__*/", js)
    out_path.write_text(html, encoding="utf-8")
    print(f"{out_path.relative_to(ROOT)}  ({len(df):,} appointments, {len(payload['segments'])} segments, {out_path.stat().st_size / 1024:.0f} KB)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the stand-alone no-show dashboard.")
    ap.add_argument("--sample-only", action="store_true", help="build only the 200-row sample dashboard")
    ap.add_argument("--predictions", type=Path, default=ROOT / "outputs" / "model" / "predictions.csv")
    ap.add_argument("--metrics", type=Path, default=ROOT / "outputs" / "model" / "model_metrics.json")
    ap.add_argument("--fairness", type=Path, default=ROOT / "outputs" / "model" / "fairness_metrics_top20.csv")
    ap.add_argument("--model", type=Path, default=ROOT / "outputs" / "model" / "model.joblib")
    ap.add_argument("--card", type=Path, default=ROOT / "outputs" / "model" / "model_card.json")
    args = ap.parse_args()
    for p in (args.predictions, args.metrics, args.fairness, args.model, args.card):
        if not p.exists():
            sys.exit(f"Missing {p}. Run scripts/train_models.py on the full data first (see README.md).")
    model_web = core.export_web_model(args.model, args.card)
    jobs = [("Sample view", ROOT / "data" / "processed" / "sample_200.csv", ROOT / "dashboard" / "noshow_dashboard_sample200.html")]
    if not args.sample_only:
        jobs.insert(0, ("Full data", ROOT / "data" / "processed" / "clean_appointments.csv", ROOT / "dashboard" / "noshow_dashboard.html"))
    for label, data, out in jobs:
        build(data, out, label, args.predictions, args.metrics, args.fairness, model_web)


if __name__ == "__main__":
    main()
