"""Shared calculations behind both dashboards: KPI tiles and chart specs.

The HTML dashboard renders the specs directly; the Dash app converts the same specs into Plotly figures.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

AGE_ORDER = ["0-12", "13-17", "18-34", "35-49", "50-64", "65+"]
LEAD_ORDER = ["Same day", "1-3 days", "4-7 days", "8-14 days", "15-30 days", "31+ days"]
WEEKDAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
PREV_ORDER = ["0", "1", "2", "3+"]
TIER_ORDER = ["Low", "Medium", "High"]
ALL = "All appointments"

# Colour "slots" (the actual colours are set in the CSS / in LIGHT below, so light and dark mode can differ).
#   slot 1 = blue (the normal bar)   slot 2 = orange (highlight / "present")   slot 3 = aqua
LIGHT = {"surface": "#ffffff", "ink": "#0f2a3f", "ink2": "#46617a", "muted": "#7b93a8",
         "grid": "#e4edf4", "axis": "#c9d8e4", 1: "#0d9488", 2: "#f97316", 3: "#4f46e5"}


def wilson(k, n, z: float = 1.96):
    """95 % confidence interval for a share k/n (works for small groups). Returns (low, high) as 0-1 numbers."""
    k, n = np.asarray(k, dtype=float), np.asarray(n, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
        half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centre - half, centre + half


def clean(v):
    """Make a number JSON-safe: NaN / inf -> None, numpy numbers -> plain Python."""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return v
    if np.isnan(f) or np.isinf(f):
        return None
    return round(f, 6)   # keep extra digits: the page rounds for display, so rounding twice could shift the last digit (0.3575 -> 0.357)


def min_group_size(n_rows: int) -> int:
    """Groups smaller than this are hidden from charts (their rates would be unreliable)."""
    return 200 if n_rows >= 100_000 else max(5, round(0.004 * n_rows))


def load_dashboard_data(data_path, predictions_path) -> pd.DataFrame:
    """Read the clean appointments and attach the risk scores (matched by appointment_id)."""
    df = pd.read_csv(data_path, dtype={"patient_id": str}, parse_dates=["appointment_date", "scheduled_at"])
    pred = pd.read_csv(predictions_path)[["appointment_id", "risk_score", "predicted_no_show", "risk_tier"]]
    out = df.merge(pred, on="appointment_id", how="left", validate="one_to_one")
    missing = int(out["risk_score"].isna().sum())
    if missing:
        raise ValueError(f"{missing} appointments have no prediction. Re-run scripts/train_models.py on the same data file.")
    out["lead_bucket"] = pd.cut(out["lead_days"], bins=[-1, 0, 3, 7, 14, 30, 100000], labels=LEAD_ORDER).astype(str)
    out["prev_group"] = out["prev_no_shows"].clip(upper=3).map({0: "0", 1: "1", 2: "2", 3: "3+"})
    out["week_start"] = out["appointment_date"] - pd.to_timedelta(out["appointment_date"].dt.weekday, unit="D")
    return out


def segments(df: pd.DataFrame) -> dict:
    """The choices of the 'Segment' drop-down: name -> yes/no mask over all rows."""
    seg = {ALL: pd.Series(True, index=df.index),
           "Female": df["gender"] == "F", "Male": df["gender"] == "M"}
    for g in AGE_ORDER:
        seg[f"Age {g}"] = df["age_group"] == g
    seg["On scholarship"] = df["scholarship"] == 1
    seg["Received an SMS reminder"] = df["sms_received"] == 1
    seg["No SMS reminder"] = df["sms_received"] == 0
    seg["Booked the same day"] = df["lead_days"] == 0
    seg["Booked 1+ days ahead"] = df["lead_days"] > 0
    seg["Patient has an earlier no-show"] = df["prev_no_shows"] >= 1
    return seg


def series(name, slot, values, lo=None, hi=None, n=None):
    return {"name": name, "slot": slot, "values": [clean(v) for v in values],
            "lo": None if lo is None else [clean(100 * v) if v is not None else None for v in lo],
            "hi": None if hi is None else [clean(100 * v) if v is not None else None for v in hi],
            "n": None if n is None else [None if (x is None or pd.isna(x)) else int(x) for x in n]}


def chart(cid, kind, title, subtitle, cats, ser, fmt="pct", ref=None, highlight=None, xlabel="", ylabel="",
          note=None, wide=False, ymax=None):
    return {"id": cid, "kind": kind, "title": title, "subtitle": subtitle, "categories": [str(c) for c in cats],
            "series": ser, "format": fmt, "ref": ref, "highlight": highlight, "xlabel": xlabel, "ylabel": ylabel,
            "note": note, "wide": wide, "ymax": ymax, "empty": len(cats) == 0 or all(
                all(v is None for v in s["values"]) for s in ser)}


def rate_table(d: pd.DataFrame, col: str, order, min_n: int) -> pd.DataFrame:
    """No-show rate per category: n, no-shows, rate (%), and a 95 % interval. Small groups are dropped."""
    g = d.groupby(col, observed=True)["no_show"].agg(n="size", k="sum")
    g = g.reindex([o for o in order if o in g.index]) if order is not None else g
    g = g[g["n"] >= min_n].copy()
    lo, hi = wilson(g["k"], g["n"])
    g["rate"] = 100 * g["k"] / g["n"]
    g["lo"], g["hi"] = lo, hi
    return g


def highest(values):
    vals = [v if v is not None else -1 for v in values]
    return [int(np.argmax(vals))] if vals and max(vals) >= 0 else None


def single_rate_chart(cid, title, subtitle, t, ref, xlabel="", kind="bar", highlight_max=True, slot=1, note=None, wide=False):
    ser = [series("No-show rate", slot, t["rate"].tolist(), t["lo"].tolist(), t["hi"].tolist(), t["n"].tolist())]
    hl = highest(ser[0]["values"]) if highlight_max else None
    return chart(cid, kind, title, subtitle, t.index.tolist(), ser, "pct", ref, hl, xlabel, "No-show rate (%)", note, wide)


def build_view(d: pd.DataFrame, ctx: dict) -> dict:
    n = len(d)
    overall = ctx["overall_rate"]
    ref = {"value": round(overall, 2), "label": f"all appointments {overall:.1f}%"}
    min_n = ctx["min_n"]
    hide_note = f"Groups with fewer than {min_n} appointments are hidden."

    rate = 100 * d["no_show"].mean() if n else float("nan")
    lo, hi = wilson(d["no_show"].sum(), n) if n else (np.nan, np.nan)
    high = d["risk_tier"] == "High"
    n_high, no_shows = int(high.sum()), int(d["no_show"].sum())
    rate_high = 100 * d.loc[high, "no_show"].mean() if n_high else float("nan")
    rate_rest = 100 * d.loc[~high, "no_show"].mean() if (n - n_high) else float("nan")
    caught = 100 * d.loc[high, "no_show"].sum() / no_shows if no_shows else float("nan")
    lift = rate_high / rate if rate and not np.isnan(rate_high) else float("nan")

    def f1(x):
        return "n/a" if x is None or np.isnan(x) else f"{x:.1f}%"

    delta = rate - overall
    tiles = [
        {"label": "Appointments", "value": f"{n:,}", "sub": f"{d['patient_id'].nunique():,} different patients"},
        {"label": "No-show rate", "value": f1(rate),
         "sub": f"95% range {100 * lo:.1f}-{100 * hi:.1f}%" + ("" if abs(delta) < 0.05 else f" · {delta:+.1f} pts vs all")},
        {"label": "Booked same day", "value": f1(100 * (d['lead_days'] == 0).mean()),
         "sub": f"average wait {d['lead_days'].mean():.1f} days"},
        {"label": "Flagged high-risk", "value": f1(100 * n_high / n),
         "sub": f"{f1(rate_high)} of them really missed (others: {f1(rate_rest)})"},
        {"label": "No-shows caught", "value": f1(caught),
         "sub": f"by the high-risk group · lift {lift:.2f}x" if not np.isnan(lift) else "n/a"},
    ]

    note = None
    if n < 100:
        note = f"Very small group (n={n}). Percentages swing a lot with a few appointments, so use this only to check the layout."
    elif n < 1000:
        note = f"Small group (n={n}): treat differences with caution; the 95% ranges on the bars are wide."
    weekly = rate_table(d, "week_start", None, min_n)
    wk_labels = [pd.Timestamp(i).strftime("%d %b") for i in weekly.index]
    weekly_rate = chart("weekly_rate", "line", "Weekly no-show rate", "Share of appointments missed, by week starting Monday (shaded band = 95% range)",
                        wk_labels, [series("No-show rate", 1, weekly["rate"].tolist(), weekly["lo"].tolist(), weekly["hi"].tolist(), weekly["n"].tolist())],
                        "pct", ref, None, "Week starting (Monday)", "No-show rate (%)",
                        "First and last weeks are partial; no appointments exist on 23, 26 and 27 May. Six weeks cannot show a long-term trend.", True)
    weekly_volume = chart("weekly_volume", "bar", "Appointments per week", "Number of appointments scheduled in each week",
                          wk_labels, [series("Appointments", 1, weekly["n"].tolist(), n=weekly["n"].tolist())], "int", None, None,
                          "Week starting (Monday)", "Appointments")
    wd = rate_table(d, "appointment_weekday", WEEKDAY_ORDER, min_n)
    weekday = single_rate_chart("weekday_rate", "No-show rate by weekday", "Highest bar in orange. " + hide_note, wd, ref, "Day of the week of the appointment")
    ag = rate_table(d, "age_group", AGE_ORDER, min_n)
    age = single_rate_chart("age_group", "No-show rate by age group", "Highest bar in orange. " + hide_note, ag, ref, "Age group (years)")
    ld = rate_table(d, "lead_bucket", LEAD_ORDER, min_n)
    lead = single_rate_chart("lead_time", "No-show rate by booking lead time",
                             "Days between booking and the appointment. Highest bar in orange.", ld, ref, "Days between booking and appointment")
    pv = rate_table(d, "prev_group", PREV_ORDER, min_n)
    prev = single_rate_chart("prev_no_shows", "No-show rate by earlier no-shows of the same patient",
                             "Only appointments on earlier days are counted (no peeking at the future).", pv, ref,
                             "Earlier no-shows of the patient")

    factors = [("Reminder SMS received", d["sms_received"] == 1), ("On scholarship (welfare programme)", d["scholarship"] == 1),
               ("Hypertension", d["hypertension"] == 1), ("Diabetes", d["diabetes"] == 1), ("Alcoholism", d["alcoholism"] == 1),
               ("Any handicap", d["has_handicap"] == 1), ("Earlier no-show on record", d["prev_no_shows"] >= 1),
               ("Male (compared with female)", d["gender"] == "M")]
    cats, a_vals, a_lo, a_hi, a_n, p_vals, p_lo, p_hi, p_n = [], [], [], [], [], [], [], [], []
    for label, mask in factors:
        ys = d.loc[~mask, "no_show"]; yp = d.loc[mask, "no_show"]
        if len(ys) < min_n and len(yp) < min_n:
            continue
        cats.append(label)
        for ysub, vals, los, his, ns in ((ys, a_vals, a_lo, a_hi, a_n), (yp, p_vals, p_lo, p_hi, p_n)):
            if len(ysub) >= min_n:
                l, h = wilson(ysub.sum(), len(ysub)); vals.append(100 * ysub.mean()); los.append(float(l)); his.append(float(h)); ns.append(len(ysub))
            else:
                vals.append(None); los.append(None); his.append(None); ns.append(len(ysub))
    fact = chart("factors", "hbar", "No-show rate with and without each factor", "Grey line = all appointments. " + hide_note, cats,
                 [series("Factor absent", 1, a_vals, a_lo, a_hi, a_n), series("Factor present", 2, p_vals, p_lo, p_hi, p_n)],
                 "pct", ref, None, "", "No-show rate (%)",
                 "Hypertension and diabetes look protective mostly because they go with older age. Compare like with like before drawing conclusions.", True)

    bs = d.groupby(["lead_bucket", "sms_received"], observed=True)["no_show"].agg(n="size", k="sum").reset_index()
    sms_cats, no_sms, yes_sms = [], [], []
    for b in LEAD_ORDER:
        row = {s: bs[(bs["lead_bucket"] == b) & (bs["sms_received"] == s)] for s in (0, 1)}
        ok = {s: (len(r) and int(r["n"].iloc[0]) >= min_n) for s, r in row.items()}
        if not any(ok.values()):
            continue
        sms_cats.append(b)
        for s, store in ((0, no_sms), (1, yes_sms)):
            r = row[s]
            store.append((100 * r["k"].iloc[0] / r["n"].iloc[0], int(r["n"].iloc[0])) if ok[s] else (None, int(r["n"].iloc[0]) if len(r) else 0))
    sms = chart("sms_by_lead", "bar", "Does an SMS reminder help? Compare within the same lead time",
                "Raw data makes SMS look harmful only because SMS goes mostly to far-ahead bookings.", sms_cats,
                [series("No SMS", 1, [v for v, _ in no_sms], n=[c for _, c in no_sms]),
                 series("SMS received", 2, [v for v, _ in yes_sms], n=[c for _, c in yes_sms])],
                "pct", ref, None, "Days between booking and appointment", "No-show rate (%)",
                "Observational data: 'associated with fewer no-shows' is fair, 'causes fewer' is not proven. " + hide_note)
    nb = rate_table(d, "neighbourhood", None, min_n)
    top = nb.sort_values("rate", ascending=False).head(10)
    bottom = nb.sort_values("rate", ascending=True).head(10)
    nb_note = "Neighbourhood = where the clinic is, not necessarily where the patient lives. " + hide_note
    nb_high = single_rate_chart("nb_high", "Highest no-show rates", f"Top {len(top)} neighbourhoods", top.rename(index=str.title), ref, "", "hbar", False, 2, nb_note)
    nb_low = single_rate_chart("nb_low", "Lowest no-show rates", f"Bottom {len(bottom)} neighbourhoods", bottom.rename(index=str.title), ref, "", "hbar", False, 1, nb_note)
    nb_rows = []
    g = d.assign(_high=high.astype(int)).groupby("neighbourhood").agg(n=("no_show", "size"), k=("no_show", "sum"), h=("_high", "sum"))
    for name, r in g.sort_values("n", ascending=False).iterrows():
        nb_rows.append([name.title(), int(r["n"]), int(r["k"]), clean(100 * r["k"] / r["n"]), clean(100 * r["h"] / r["n"]), bool(r["n"] >= min_n)])
    n_bins = 10 if n >= 2000 else 5 if n >= 100 else 3
    if n >= 30:
        ranks = d["risk_score"].rank(method="first")
        bins = pd.qcut(ranks, n_bins, labels=False) + 1
        dec = d.assign(_b=bins).groupby("_b")["no_show"].agg(n="size", k="sum")
        dec_lo, dec_hi = wilson(dec["k"], dec["n"])
        dec_cats = [f"{i}" for i in dec.index]
        decile = chart("decile", "bar", f"Do higher scores mean more no-shows? ({n_bins} equal-sized groups)",
                       "Appointments ranked by risk score inside the selected segment; bars = real no-show rate.", dec_cats,
                       [series("No-show rate", 1, (100 * dec["k"] / dec["n"]).tolist(), dec_lo.tolist(), dec_hi.tolist(), dec["n"].tolist())],
                       "pct", ref, None, f"Risk group (1 = lowest scores, {n_bins} = highest)", "No-show rate (%)")
    else:
        decile = chart("decile", "bar", "Do higher scores mean more no-shows?", "Not enough appointments in this segment.", [], [], "pct")

    tg = d.groupby("risk_tier", observed=True)["no_show"].agg(n="size", k="sum").reindex(TIER_ORDER).dropna()
    tg = tg[tg["n"] >= min(min_n, 5)]
    tl, th = wilson(tg["k"], tg["n"])
    tier = chart("tier", "bar", "Real no-show rate by risk tier",
                 "High = the riskiest 20% of all appointments, Medium = next 30%, Low = lowest 50% (cut-offs set on the whole data set).",
                 tg.index.tolist(), [series("No-show rate", 1, (100 * tg["k"] / tg["n"]).tolist(), tl.tolist(), th.tolist(), tg["n"].tolist())],
                 "pct", ref, highest((100 * tg["k"] / tg["n"]).tolist()), "Risk tier", "No-show rate (%)")

    edges = ctx["score_edges"]
    idx = np.clip(np.digitize(d["risk_score"], edges[1:-1]), 0, len(edges) - 2)
    dd = pd.DataFrame({"b": idx, "y": d["no_show"].to_numpy()})
    shares = {}
    for y in (0, 1):
        counts = dd[dd["y"] == y]["b"].value_counts().reindex(range(len(edges) - 1), fill_value=0)
        shares[y] = (100 * counts / max(counts.sum(), 1)).tolist()
    sd = chart("score_dist", "bar", "How scores are spread for attended vs missed appointments",
               "Each group adds up to 100%. The two shapes overlap a lot: the score ranks risk, it cannot say who will miss.",
               [f"{edges[i]:.2f}" for i in range(len(edges) - 1)],
               [series("Attended", 1, shares[0]), series("No-show", 2, shares[1])], "pct", None, None, "Risk score (start of each band)", "Share of the group (%)")

    return {"n": n, "note": note, "tiles": tiles,
            "pred_tiles": [
                {"label": "Flagged as high-risk", "value": f1(100 * n_high / n), "sub": f"{n_high:,} appointments"},
                {"label": "Real no-show rate: flagged", "value": f1(rate_high), "sub": f"average in this segment {f1(rate)}"},
                {"label": "Real no-show rate: not flagged", "value": f1(rate_rest), "sub": "everyone else"},
                {"label": "No-shows caught", "value": f1(caught), "sub": "share of all no-shows inside the flagged group"}],
            "sections": {"trends": [weekly_rate, weekly_volume, weekday],
                         "patients": [age, lead, fact, sms, prev],
                         "places": [nb_high, nb_low],
                         "predictions": [decile, tier, sd]},
            "neighbourhood_table": nb_rows}


def model_level_charts(metrics: dict, fairness: pd.DataFrame) -> list:
    models = metrics["models"]
    names = list(models)
    cmp_chart = chart("model_compare", "hbar", "Model comparison on the held-out test set",
                      "ROC-AUC and PR-AUC (1.0 = perfect). Random guessing: ROC-AUC 0.50, PR-AUC about 0.20.", names,
                      [series("ROC-AUC", 1, [models[m]["roc_auc"] for m in names]),
                       series("PR-AUC", 2, [models[m]["pr_auc"] for m in names])], "dec3", None, None, "", "Score",
                      f"Best by cross-validation: {metrics['best_model']}. The four real models are practically tied; lead time alone already gives a ROC-AUC of "
                      f"{models['Baseline (lead time only)']['roc_auc']:.3f}.", True, 1)
    label = {"gender": lambda g: {"F": "Female", "M": "Male"}.get(g, g), "age group": lambda g: f"Age {g}",
             "scholarship": lambda g: "On scholarship" if str(g) in ("1", "1.0") else "Not on scholarship"}
    f = fairness[fairness["enough_data"]]
    cats = [label[a](g) for a, g in zip(f["attribute"], f["group"])]
    fair_chart = chart("fairness", "hbar", "Fairness check: who gets flagged? (riskiest 20% scenario, test set)",
                       "One cut-off for everyone flags young people far more often than older people.", cats,
                       [series("Share flagged as high-risk", 1, (100 * f["flagged_share"]).tolist()),
                        series("Real no-shows caught", 2, (100 * f["recall"]).tolist())], "pct", None, None, "", "Percent",
                       "Real no-show rates differ by age, so some gap is expected, but the size matters: see the report (Responsible use).", True, 100)
    return [cmp_chart, fair_chart]


def evaluation_block(metrics: dict) -> dict:
    """Held-out test-set results for the chosen model. Model-level: the same for every segment."""
    best = metrics["best_model"]
    m = metrics["models"][best]
    cm = m["confusion_matrix"]
    ci = m.get("ci95", {})
    n = m["n"]

    def ci_text(key, fmt="{:.3f}"):
        return f"95% range {fmt.format(ci[key][0])}-{fmt.format(ci[key][1])}" if key in ci else ""

    def cell(k, sub, tone):
        return {"value": f"{k:,}", "sub": sub, "tone": tone}

    pr_random = m["positives"] / n
    tiles = [
        {"label": "Accuracy", "value": f"{100 * m['accuracy']:.1f}%",
         "sub": f"always guessing 'attends' gives {100 * (n - m['positives']) / n:.1f}%"},
        {"label": "Precision", "value": f"{100 * m['precision']:.1f}%",
         "sub": "of flagged appointments, the share that really missed"},
        {"label": "Recall", "value": f"{100 * m['recall']:.1f}%",
         "sub": "of real no-shows, the share that was flagged"},
        {"label": "F1 score", "value": f"{m['f1']:.3f}", "sub": ci_text("f1") or "balance of precision and recall"},
        {"label": "ROC-AUC", "value": f"{m['roc_auc']:.3f}",
         "sub": (ci_text("roc_auc") + " · random 0.50") if "roc_auc" in ci else "random 0.50"},
        {"label": "PR-AUC", "value": f"{m['pr_auc']:.3f}",
         "sub": (ci_text("pr_auc") + f" · random {pr_random:.3f}") if "pr_auc" in ci else f"random {pr_random:.3f}"},
    ]
    confusion = {
        "title": "Confusion matrix at the chosen cut-off",
        "subtitle": f"Rows show what really happened; columns show what {best} said on the {n:,} held-out test appointments.",
        "head": "Actual outcome",
        "columns": [f"Flagged high-risk (score ≥ {m['threshold']:.3f})", "Not flagged"],
        "rows": [
            {"label": "No-show", "cells": [
                cell(cm["tp"], f"true positives · {100 * m['recall']:.1f}% of no-shows caught", "good"),
                cell(cm["fn"], "false negatives · no-shows missed", "miss")]},
            {"label": "Attended", "cells": [
                cell(cm["fp"], "false positives · unnecessary flags", "miss"),
                cell(cm["tn"], f"true negatives · {100 * cm['tn'] / (cm['tn'] + cm['fp']):.1f}% of attendees not flagged", "good")]},
        ],
        "note": "Each cell shows the number of test appointments. Counts come from outputs/model/model_metrics.json; "
                "the cut-off was chosen during training, not after seeing this test set.",
    }
    return {
        "tiles": tiles,
        "blurb": f"Measured once on the {n:,} held-out test appointments, which the model never saw while training. "
                 "These figures describe the whole model, so they stay the same for every segment.",
        "confusion": confusion,
    }


def export_web_model(bundle_path, card_path) -> dict:
    """Export the fitted model and its preprocessing so the browser can score an appointment offline."""
    import base64

    import joblib

    bundle = joblib.load(bundle_path)
    card = json.loads(Path(card_path).read_text(encoding="utf-8"))
    pipe = bundle["pipeline"]
    prep = pipe.named_steps["prep"]
    fitted = list(prep.transformers_)
    num_steps = fitted[0][1].named_steps
    cat_cols = list(fitted[1][2])
    onehot = fitted[1][1].named_steps["onehot"]

    num_features = list(bundle["numeric_features"])
    num_median = [float(v) for v in num_steps["fill"].statistics_]
    num_mean = [float(v) for v in num_steps["scale"].mean_]
    num_scale = [float(v) for v in num_steps["scale"].scale_]

    offset, cats = len(num_mean), []
    for f, name in enumerate(cat_cols):
        mapping = onehot._default_to_infrequent_mappings[f]
        values = {str(c): int(mapping[i]) if mapping is not None else i for i, c in enumerate(onehot.categories_[f])}
        unknown = int(onehot._n_features_outs[f] - 1) if onehot._infrequent_indices[f] is not None else None
        cats.append({"name": name, "offset": offset, "values": values, "unknown": unknown})
        offset += int(onehot._n_features_outs[f])

    clf = pipe.named_steps["model"]
    feats, rights, thrs, vals, offsets = [], [], [], [], [0]
    for est in clf.estimators_:
        tree = est.tree_
        base = offsets[-1]
        for i in range(tree.node_count):
            left, right = int(tree.children_left[i]), int(tree.children_right[i])
            if left == -1:
                feats.append(-1)
                rights.append(0)
                thrs.append(0.0)
                vals.append(float(tree.value[i][0][1]))
            else:
                if left != i + 1 or right <= i:
                    raise ValueError("tree nodes are not stored in left-first order")
                feats.append(int(tree.feature[i]))
                rights.append(right)
                thrs.append(float(tree.threshold[i]))
                vals.append(0.0)
        offsets.append(base + tree.node_count)

    n_nodes = offsets[-1]
    raw = (np.asarray(thrs, dtype="<f8").tobytes()
           + np.asarray(vals, dtype="<f4").tobytes()
           + np.asarray(feats, dtype=np.int8).tobytes()
           + (b"\x00" if n_nodes % 2 else b"")
           + np.asarray(rights, dtype="<u2").tobytes())

    return {
        "n_trees": len(clf.estimators_),
        "n_features": offset,
        "n_nodes": n_nodes,
        "num_features": num_features,
        "num_median": num_median,
        "num_mean": num_mean,
        "num_scale": num_scale,
        "cats": cats,
        "forest": {"b64": base64.b64encode(raw).decode("ascii"), "offsets": offsets},
        "trained_rows": int(bundle["trained_on_rows"]),
        "threshold": float(bundle["threshold"]),
        "tier_cutoffs": {"high": float(card["tier_cutoffs"]["high"]), "medium": float(card["tier_cutoffs"]["medium"])},
        "age_labels": AGE_ORDER,
        "weekdays": WEEKDAY_ORDER,
        "known_neighbourhoods": sorted(str(c) for c in onehot.categories_[cat_cols.index("neighbourhood")]),
        "max_lead_days_seen": 179,
        "rare_weekday": "Saturday",
        "actions": {
            "High": "Consider an extra reminder or a friendly confirmation call. Do not cancel, double-book or reduce care.",
            "Medium": "Standard reminder process.",
            "Low": "No extra action needed.",
        },
        "policy": "Decision support only: use the tier to decide who may get an extra reminder or confirmation call. "
                  "Never use it to refuse, delay or de-prioritise care. The score ranks appointments; it is not a probability.",
    }


def web_age_group(age: float) -> str:
    cuts = [12, 17, 34, 49, 64]
    for label, cut in zip(AGE_ORDER, cuts):
        if age <= cut:
            return label
    return AGE_ORDER[-1]


def score_web_model(model: dict, item: dict) -> dict:
    """Score one appointment with the exported web model (same calculation the browser runs)."""
    import base64

    raw = base64.b64decode(model["forest"]["b64"])
    n_nodes = model["n_nodes"]
    thr = np.frombuffer(raw, dtype="<f8", count=n_nodes, offset=0)
    val = np.frombuffer(raw, dtype="<f4", count=n_nodes, offset=8 * n_nodes)
    feat = np.frombuffer(raw, dtype=np.int8, count=n_nodes, offset=12 * n_nodes)
    right_off = 13 * n_nodes + (n_nodes % 2)
    right = np.frombuffer(raw, dtype="<u2", count=n_nodes, offset=right_off)

    x = np.zeros(model["n_features"], dtype=float)
    for i, name in enumerate(model["num_features"]):
        v = item.get(name)
        if name == "is_same_day":
            v = 1 if item.get("lead_days") == 0 else 0
        if v is None:
            v = model["num_median"][i]
        x[i] = (float(v) - model["num_mean"][i]) / model["num_scale"][i]

    age = float(item.get("age", 0))
    keys = {"gender": lambda: str(item.get("gender", "")),
            "neighbourhood": lambda: str(item.get("neighbourhood", "")).strip().upper(),
            "appointment_weekday": lambda: str(item.get("appointment_weekday", "")),
            "age_group": lambda: web_age_group(age)}
    for spec in model["cats"]:
        key = keys[spec["name"]]()
        col = spec["values"].get(key, spec["unknown"])
        if col is not None:
            x[spec["offset"] + col] = 1.0

    offsets = model["forest"]["offsets"]
    total = 0.0
    for t in range(model["n_trees"]):
        base, i = offsets[t], offsets[t]
        while True:
            f = int(feat[i])
            if f < 0:
                total += float(val[i])
                break
            i = i + 1 if x[f] <= thr[i] else base + int(right[i])
    score = total / model["n_trees"]
    high, medium = model["tier_cutoffs"]["high"], model["tier_cutoffs"]["medium"]
    tier = "High" if score >= high else "Medium" if score >= medium else "Low"
    warnings = []
    nb = keys["neighbourhood"]()
    if nb not in model["known_neighbourhoods"]:
        warnings.append("Neighbourhood was not in the training data; it is treated as 'other', so this score is less reliable.")
    if float(item.get("lead_days", 0)) > model["max_lead_days_seen"]:
        warnings.append(f"Lead time is longer than any seen in training ({model['max_lead_days_seen']} days); treat the score with extra caution.")
    if item.get("appointment_weekday") == model["rare_weekday"]:
        warnings.append("Saturday appointments are very rare in the training data (39 of 110,516).")
    return {"risk_score": round(score, 4), "risk_tier": tier, "flagged": bool(score >= model["threshold"]),
            "suggested_action": model["actions"][tier], "warnings": warnings}


WEB_EXAMPLE_COLS = ["age", "gender", "neighbourhood", "appointment_weekday", "lead_days", "prev_appointments",
                    "prev_no_shows", "handicap", "scholarship", "hypertension", "diabetes", "alcoholism", "sms_received"]


def web_examples(df: pd.DataFrame) -> list[dict]:
    """A few real appointments (up to two per risk tier) for the calculator's Fill data button."""
    sub = df.dropna(subset=WEB_EXAMPLE_COLS)
    picks = []
    if "risk_tier" in sub.columns and sub["risk_tier"].notna().any():
        for tier in ("Low", "Medium", "High"):
            part = sub[sub["risk_tier"] == tier]
            if len(part):
                picks.append(part.sample(min(2, len(part)), random_state=17))
    if not picks:
        picks.append(sub.sample(min(3, len(sub)), random_state=17))
    out = []
    for part in picks:
        for _, r in part.iterrows():
            item = {}
            for c in WEB_EXAMPLE_COLS:
                v = r[c]
                item[c] = float(v) if c == "age" else str(v) if c in ("gender", "neighbourhood", "appointment_weekday") else int(v)
            out.append(item)
    return out


def build_dashboard(df: pd.DataFrame, metrics: dict, fairness: pd.DataFrame, label: str, source_note: str,
                    model_web: dict | None = None) -> dict:
    n = len(df)
    best = metrics["best_model"]
    bm = metrics["models"][best]
    edges = np.linspace(df["risk_score"].min(), df["risk_score"].max() + 1e-9, 11)
    ctx = {"overall_rate": 100 * df["no_show"].mean(), "min_n": min_group_size(n), "score_edges": edges}
    seg_masks = segments(df)
    views = {}
    model_charts = model_level_charts(metrics, fairness)
    for name, mask in seg_masks.items():
        sub = df[mask]
        if len(sub) < 10:
            continue
        v = build_view(sub, ctx)
        v["sections"]["predictions"] = v["sections"]["predictions"] + model_charts
        views[name] = v
    payload = {
        "meta": {"title": "Healthcare Appointment No-Show Dashboard — Model Evaluation", "label": label, "is_sample": n < 5000, "rows": n,
                 "date_from": str(df["appointment_date"].min().date()), "date_to": str(df["appointment_date"].max().date()),
                 "overall_rate": round(ctx["overall_rate"], 2), "min_group": ctx["min_n"], "source_note": source_note,
                 "best_model": best, "test_roc_auc": round(bm["roc_auc"], 3), "test_pr_auc": round(bm["pr_auc"], 3),
                 "test_rows": metrics["split"]["test_rows"], "top20_recall": round(bm["recall_top"], 4),
                 "top20_precision": round(bm["precision_top"], 4)},
        "segments": list(views), "views": views, "evaluation": evaluation_block(metrics)}
    if model_web is not None:
        web = dict(model_web)
        web["examples"] = web_examples(df)
        payload["model_web"] = web
    return payload


def to_plotly(spec: dict) -> dict:
    """Turn a chart spec into a Plotly figure (a plain dict that dash.dcc.Graph accepts). Light theme."""
    c = LIGHT
    kind, ser, cats = spec["kind"], spec["series"], spec["categories"]
    horizontal = kind == "hbar"
    fmt = spec["format"]
    unit = "%" if fmt == "pct" else ""
    val_fmt = {"pct": ",.1f", "int": ",.0f", "dec3": ".3f"}[fmt]
    tick_fmt = ".1f" if fmt == "dec3" else ".0f"
    traces = []
    for s in ser:
        vals = s["values"]
        colors = c[s["slot"]]
        if spec.get("highlight") and len(ser) == 1:
            colors = [c[2] if i in spec["highlight"] else c[1] for i in range(len(vals))]
        custom = [[("" if n is None else f"{n:,}"),
                   ("" if (s["lo"] is None or s["lo"][i] is None) else f"{s['lo'][i]:.1f}-{s['hi'][i]:.1f}{unit}")]
                  for i, n in enumerate(s["n"] or [None] * len(vals))]
        hover = (f"<b>%{{{'x' if horizontal else 'y'}:{val_fmt}}}{unit}</b> {s['name']}<br>%{{{'y' if horizontal else 'x'}}}"
                 "<br>n = %{customdata[0]}<br>95% range %{customdata[1]}<extra></extra>")
        base = {"name": s["name"], "customdata": custom, "hovertemplate": hover}
        if kind == "line":
            xs = cats
            traces.append({**base, "type": "scatter", "mode": "lines+markers", "x": xs, "y": vals,
                           "line": {"color": c[s["slot"]], "width": 2}, "marker": {"size": 8, "color": c[s["slot"]], "line": {"color": c["surface"], "width": 2}}})
            if s["lo"] is not None:
                traces.insert(0, {"type": "scatter", "x": xs, "y": s["hi"], "mode": "lines", "line": {"width": 0}, "hoverinfo": "skip", "showlegend": False})
                traces.insert(1, {"type": "scatter", "x": xs, "y": s["lo"], "mode": "lines", "line": {"width": 0}, "fill": "tonexty",
                                  "fillcolor": "rgba(13,148,136,0.14)", "hoverinfo": "skip", "showlegend": False})
        else:
            err = None
            if s["lo"] is not None:
                plus = [None if (h is None or v is None) else max(h - v, 0) for h, v in zip(s["hi"], vals)]
                minus = [None if (l is None or v is None) else max(v - l, 0) for l, v in zip(s["lo"], vals)]
                err = {"type": "data", "symmetric": False, "array": plus, "arrayminus": minus, "color": c["ink2"], "thickness": 1, "width": 0}
            trace = {**base, "type": "bar", "marker": {"color": colors}, "orientation": "h" if horizontal else "v"}
            if horizontal:
                trace.update(x=vals, y=cats)
                if err:
                    trace["error_x"] = err
            else:
                trace.update(x=cats, y=vals)
                if err:
                    trace["error_y"] = err
            if len(ser) == 1:
                trace.update(text=[("" if v is None else format(v, val_fmt) + unit) for v in vals], textposition="outside", cliponaxis=False)
            traces.append(trace)
    value_axis = {"title": {"text": spec["ylabel"] if not horizontal else spec["ylabel"]}, "gridcolor": c["grid"], "zerolinecolor": c["axis"],
                  "tickformat": tick_fmt, "ticksuffix": unit, "rangemode": "tozero", "showline": False}
    if spec.get("ymax"):
        value_axis["range"] = [0, spec["ymax"]]
    cat_axis = {"title": {"text": spec["xlabel"]}, "showgrid": False, "linecolor": c["axis"], "type": "category"}
    layout = {"title": {"text": f"<b>{spec['title']}</b><br><span style='font-size:12px;color:{c['ink2']}'>{spec['subtitle']}</span>", "x": 0, "xanchor": "left"},
              "paper_bgcolor": c["surface"], "plot_bgcolor": c["surface"], "font": {"color": c["ink2"], "size": 12},
              "margin": {"l": 60 if not horizontal else 190, "r": 30, "t": 90, "b": 70}, "bargap": 0.45, "barmode": "group",
              "showlegend": len(ser) > 1, "legend": {"orientation": "h", "y": -0.25}, "hoverlabel": {"bgcolor": c["surface"], "font": {"color": c["ink"]}},
              "height": 330 if not horizontal else max(300, 38 * len(cats) + 150)}
    if horizontal:
        layout["xaxis"] = value_axis
        layout["yaxis"] = {**cat_axis, "autorange": "reversed", "title": {"text": ""}}
    else:
        layout["xaxis"] = cat_axis
        layout["yaxis"] = value_axis
    shapes, annotations = [], []
    if spec.get("ref"):
        v = spec["ref"]["value"]
        if horizontal:
            shapes.append({"type": "line", "xref": "x", "yref": "paper", "x0": v, "x1": v, "y0": 0, "y1": 1, "line": {"color": c["muted"], "width": 1}})
            annotations.append({"x": v, "y": 1.02, "xref": "x", "yref": "paper", "text": spec["ref"]["label"], "showarrow": False, "font": {"size": 11, "color": c["ink2"]}})
        else:
            shapes.append({"type": "line", "xref": "paper", "yref": "y", "x0": 0, "x1": 1, "y0": v, "y1": v, "line": {"color": c["muted"], "width": 1}})
            annotations.append({"x": 0, "y": v, "xref": "paper", "yref": "y", "text": spec["ref"]["label"], "showarrow": False, "xanchor": "left", "yanchor": "bottom", "font": {"size": 11, "color": c["ink2"]}})
    layout["shapes"], layout["annotations"] = shapes, annotations
    return {"data": traces, "layout": layout}


def load_metrics(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))
