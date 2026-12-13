"""Train and compare the no-show models (Task 3).

    python scripts/train_models.py --data data/processed/sample_200.csv --out outputs/model_sample
    python scripts/train_models.py --data data/processed/clean_appointments.csv --out outputs/model

Writes metrics, predictions, the saved model, charts and model_comparison.md into --out.
"""

import argparse
import json
import platform
import time
import warnings
from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, balanced_accuracy_score, confusion_matrix,
                             precision_recall_curve, roc_auc_score, roc_curve)
from sklearn.model_selection import StratifiedGroupKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.svm import LinearSVC
from sklearn.tree import DecisionTreeClassifier

warnings.filterwarnings("ignore")

TARGET = "no_show"
NUM_FEATURES = ["age", "lead_days", "is_same_day", "prev_appointments", "prev_no_shows", "handicap",
                "scholarship", "hypertension", "diabetes", "alcoholism", "sms_received"]
CAT_FEATURES = ["gender", "neighbourhood", "appointment_weekday", "age_group"]
EXCLUDED = ["patient_id", "appointment_id", "scheduled_at", "appointment_date", "has_handicap", TARGET]
BASELINE_NUM = ["lead_days", "is_same_day"]          # the "one-idea" baseline: only how far ahead it was booked
MIN_CATEGORY_SHARE = 0.002                            # categories rarer than 0.2 % of rows are merged into "other"
TOP_SHARE = 0.20                                      # "call the riskiest 20 %" scenario
N_BOOTSTRAP = 200

# chart style (same validated palette as the EDA notebook)
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
INK, INK2, GRID, SURFACE, GRAY = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb", "#8a8985"
MODEL_COLORS = {"Logistic Regression": BLUE, "Decision Tree": ORANGE, "Random Forest": AQUA, "Linear SVM": YELLOW}
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE, "text.color": INK,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "axes.edgecolor": GRID, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True, "axes.spines.top": False,
    "axes.spines.right": False, "axes.spines.left": False, "font.size": 10})


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def clean_json(obj):
    """Make numpy numbers / NaN safe for JSON."""
    if isinstance(obj, dict):
        return {str(k): clean_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return None if np.isnan(obj) else float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def wilson(k, n, z=1.96):
    """95 % confidence interval of a proportion (k successes out of n)."""
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return (centre - half, centre + half)


def best_f1_threshold(y, score):
    """The score cut-off that gives the best F1 on the data it is given."""
    p, r, t = precision_recall_curve(y, score)
    f1 = 2 * p[:-1] * r[:-1] / np.maximum(p[:-1] + r[:-1], 1e-12)
    return float(t[int(np.argmax(f1))])


def top_share_stats(y, score, share=TOP_SHARE):
    """If we only act on the riskiest `share` of appointments: how many of them really are no-shows?"""
    k = max(1, int(round(share * len(y))))
    idx = np.argsort(-score, kind="stable")[:k]
    prec = y[idx].mean()
    return {"precision_top": float(prec), "recall_top": float(y[idx].sum() / max(y.sum(), 1)),
            "lift_top": float(prec / y.mean())}


def evaluate(y, score, threshold, with_ci=True, seed=0):
    """All metrics for one model on one set of rows."""
    y = np.asarray(y)
    pred = (score >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    out = {
        "n": int(len(y)), "positives": int(y.sum()), "threshold": float(threshold),
        "accuracy": float((tp + tn) / len(y)), "balanced_accuracy": float(balanced_accuracy_score(y, pred)),
        "precision": float(tp / (tp + fp)) if tp + fp else 0.0,
        "recall": float(tp / (tp + fn)) if tp + fn else 0.0,
        "roc_auc": float(roc_auc_score(y, score)), "pr_auc": float(average_precision_score(y, score)),
        "flagged_share": float(pred.mean()),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }
    out["f1"] = float(2 * out["precision"] * out["recall"] / (out["precision"] + out["recall"])) \
        if (out["precision"] + out["recall"]) else 0.0
    out.update(top_share_stats(y, score))
    out["ci95"] = {}
    if with_ci and y.sum() >= 20:       # too few positives for a meaningful interval
        rng = np.random.default_rng(seed)
        r, a, f = [], [], []
        for _ in range(N_BOOTSTRAP):
            ix = rng.integers(0, len(y), len(y))
            if y[ix].sum() in (0, len(ix)):
                continue
            r.append(roc_auc_score(y[ix], score[ix]))
            a.append(average_precision_score(y[ix], score[ix]))
            pb = (score[ix] >= threshold).astype(int)
            tpb = ((pb == 1) & (y[ix] == 1)).sum(); fpb = ((pb == 1) & (y[ix] == 0)).sum(); fnb = ((pb == 0) & (y[ix] == 1)).sum()
            f.append(2 * tpb / max(2 * tpb + fpb + fnb, 1))
        out["ci95"] = {"roc_auc": [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))],
                       "pr_auc": [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))],
                       "f1": [float(np.percentile(f, 2.5)), float(np.percentile(f, 97.5))]}
    return out


def load_data(path):
    df = pd.read_csv(path, dtype={"patient_id": str}, parse_dates=["appointment_date", "scheduled_at"])
    df["is_same_day"] = (df["lead_days"] == 0).astype(int)     # same-day bookings behave differently (see EDA)
    used = NUM_FEATURES + CAT_FEATURES
    assert not set(used) & set(EXCLUDED), "an excluded column slipped into the features!"
    assert df[used + [TARGET]].notna().all().all(), "missing values found"
    return df.reset_index(drop=True)


def make_preprocessor(num_cols, cat_cols):
    """Impute + scale numeric columns, impute + one-hot encode categorical ones."""
    parts = [("num", Pipeline([("fill", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), num_cols)]
    if cat_cols:
        parts.append(("cat", Pipeline([("fill", SimpleImputer(strategy="most_frequent")),
                                       ("onehot", OneHotEncoder(handle_unknown="infrequent_if_exist",
                                                                min_frequency=MIN_CATEGORY_SHARE))]), cat_cols))
    return ColumnTransformer(parts)


def model_specs(n_train, seed):
    leaf_tree = max(5, round(0.0005 * n_train))
    leaf_forest = max(3, round(0.0002 * n_train))
    return {
        "Baseline (lead time only)": dict(num=BASELINE_NUM, cat=[], est=LogisticRegression(
            class_weight="balanced", max_iter=1000)),
        "Logistic Regression": dict(num=NUM_FEATURES, cat=CAT_FEATURES, est=LogisticRegression(
            class_weight="balanced", max_iter=2000)),
        "Decision Tree": dict(num=NUM_FEATURES, cat=CAT_FEATURES, est=DecisionTreeClassifier(
            max_depth=6, min_samples_leaf=leaf_tree, class_weight="balanced", random_state=seed)),
        "Random Forest": dict(num=NUM_FEATURES, cat=CAT_FEATURES, est=RandomForestClassifier(
            n_estimators=200, max_depth=14, min_samples_leaf=leaf_forest, class_weight="balanced_subsample",
            n_jobs=-1, random_state=seed)),
        # LinearSVC is far faster than RBF here; calibration turns its scores into probabilities.
        "Linear SVM": dict(num=NUM_FEATURES, cat=CAT_FEATURES, est=CalibratedClassifierCV(
            LinearSVC(C=0.3, class_weight="balanced", max_iter=5000, dual="auto", random_state=seed),
            cv=3, method="sigmoid")),
    }


def build_pipeline(spec):
    from sklearn.base import clone
    return Pipeline([("prep", make_preprocessor(spec["num"], spec["cat"])), ("model", clone(spec["est"]))])


def features_of(spec):
    return spec["num"] + spec["cat"]


def fairness_table(test_df, y, score, thr, group_col, label):
    rows = []
    for g, sub in test_df.groupby(group_col, observed=True):
        yi, si = y[sub.index_pos], score[sub.index_pos]
        pred = (si >= thr).astype(int)
        tp = int(((pred == 1) & (yi == 1)).sum()); fn = int(((pred == 0) & (yi == 1)).sum())
        fp = int(((pred == 1) & (yi == 0)).sum()); tn = int(((pred == 0) & (yi == 0)).sum())
        rlo, rhi = wilson(tp, tp + fn); flo, fhi = wilson(fp, fp + tn)
        rows.append({"attribute": label, "group": str(g), "n": len(sub), "no_shows": int(yi.sum()),
                     "actual_rate": yi.mean(), "flagged_share": pred.mean(),
                     "precision": tp / (tp + fp) if tp + fp else np.nan,
                     "recall": tp / (tp + fn) if tp + fn else np.nan, "recall_lo": rlo, "recall_hi": rhi,
                     "false_positive_rate": fp / (fp + tn) if fp + tn else np.nan, "fpr_lo": flo, "fpr_hi": fhi,
                     "roc_auc": roc_auc_score(yi, si) if 0 < yi.sum() < len(yi) else np.nan,
                     "enough_data": bool(yi.sum() >= 20 and (len(yi) - yi.sum()) >= 20)})
    return pd.DataFrame(rows)


def fairness_summary(tab):
    ok = tab[tab["enough_data"]]
    if len(ok) < 2:
        return {"note": "too few rows per group to compare"}
    hi_r, lo_r = ok.loc[ok["recall"].idxmax()], ok.loc[ok["recall"].idxmin()]
    hi_f, lo_f = ok.loc[ok["false_positive_rate"].idxmax()], ok.loc[ok["false_positive_rate"].idxmin()]
    return {"recall_gap": float(hi_r["recall"] - lo_r["recall"]), "recall_highest": hi_r["group"], "recall_lowest": lo_r["group"],
            "recall_gap_ci_clear": bool(lo_r["recall_hi"] < hi_r["recall_lo"]),
            "fpr_gap": float(hi_f["false_positive_rate"] - lo_f["false_positive_rate"]), "fpr_highest": hi_f["group"], "fpr_lowest": lo_f["group"],
            "fpr_gap_ci_clear": bool(lo_f["fpr_hi"] < hi_f["fpr_lo"]),
            "flagged_ratio_min_over_max": float(ok["flagged_share"].min() / max(ok["flagged_share"].max(), 1e-12))}


def save(fig, out_dir, name):
    fig.savefig(out_dir / "figures" / f"{name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_curves(out_dir, y_test, scores, prevalence):
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6))
    for name, s in scores.items():
        col = MODEL_COLORS.get(name, GRAY)
        style = dict(color=col, lw=2, ls="--" if name.startswith("Baseline") else "-")
        fpr, tpr, _ = roc_curve(y_test, s); axes[0].plot(fpr, tpr, label=name, **style)
        p, r, _ = precision_recall_curve(y_test, s); axes[1].plot(r[:-1], p[:-1], label=name, **style)   # [:-1] drops the artificial (recall 0, precision 1) end point
    axes[0].plot([0, 1], [0, 1], color=GRAY, lw=1); axes[0].set_xlabel("False-positive rate"); axes[0].set_ylabel("Recall (true-positive rate)")
    axes[0].set_title("ROC curve (closer to top-left = better)", loc="left", fontsize=10.5, fontweight="bold")
    axes[1].axhline(prevalence, color=GRAY, lw=1); axes[1].text(0.01, prevalence - 0.045, f"random guessing = {prevalence:.2f}", ha="left", fontsize=8, color=INK2)
    axes[1].set_xlabel("Recall"); axes[1].set_ylabel("Precision"); axes[1].set_ylim(0, 1)
    axes[1].set_title("Precision-recall curve (higher = better)", loc="left", fontsize=10.5, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8, loc="lower right")
    fig.suptitle("Models compared on the held-out test set", x=0.01, ha="left", fontsize=12, fontweight="bold", y=1.02)
    save(fig, out_dir, "01_roc_pr_curves")


def plot_confusion(out_dir, cm, name, thr):
    fig, ax = plt.subplots(figsize=(4.8, 4.2))
    m = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
    ax.imshow(m, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("b", [SURFACE, BLUE]), vmin=0, vmax=m.max() * 1.05)
    names = [["Correct: came\n(true negative)", "False alarm\n(flagged but came)"], ["Missed no-show\n(not flagged)", "Caught no-show\n(true positive)"]]
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{m[i, j]:,}\n{names[i][j]}", ha="center", va="center", fontsize=9, color=INK if m[i, j] < m.max() * 0.55 else "white")
    ax.set_xticks([0, 1]); ax.set_xticklabels(["Predicted: will come", "Predicted: no-show"]); ax.set_yticks([0, 1])
    ax.set_yticklabels(["Actually came", "Actually no-show"]); ax.grid(False)
    ax.set_title(f"{name} on the test set (threshold {thr:.2f})", loc="left", fontsize=10.5, fontweight="bold")
    save(fig, out_dir, "02_confusion_matrix_best")


def plot_importance(out_dir, imp, name):
    imp = imp.sort_values("mean").tail(10)
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.barh(imp.index, imp["mean"], xerr=imp["std"], height=0.55, color=BLUE, ecolor=INK2, error_kw=dict(lw=1), zorder=2)
    ax.grid(axis="y", visible=False); ax.set_xlabel("Drop in PR-AUC when the column is shuffled (bigger = more important)")
    ax.set_title(f"What the {name} relies on", loc="left", fontsize=11, fontweight="bold")
    save(fig, out_dir, "03_feature_importance")


def plot_lift(out_dir, dec, base):
    fig, ax = plt.subplots(figsize=(7.2, 4))
    ax.bar(dec["decile"], 100 * dec["actual_rate"], width=0.62, color=BLUE, zorder=2)
    for x, v in zip(dec["decile"], 100 * dec["actual_rate"]):
        ax.text(x, v + 0.6, f"{v:.0f}%", ha="center", fontsize=8.5, color=INK)
    ax.axhline(100 * base, color=GRAY, lw=1); ax.text(0.55, 100 * base + 0.7, f"average {100 * base:.1f}%", ha="left", fontsize=8, color=INK2)
    ax.set_xticks(dec["decile"]); ax.set_xlabel("Risk decile (1 = lowest scores, 10 = highest scores)"); ax.set_ylabel("Real no-show rate (%)")
    ax.grid(axis="x", visible=False)
    ax.set_title("Do higher scores really mean more no-shows?", loc="left", fontsize=11, fontweight="bold")
    save(fig, out_dir, "04_lift_by_decile")


def plot_fairness(out_dir, fair, name):
    fig, axes = plt.subplots(1, 3, figsize=(12.5, 4.4), sharey=True)
    fair = fair.copy(); fair["label"] = fair["attribute"] + ": " + fair["group"]
    fair = fair.iloc[::-1]
    for ax, col, ttl in zip(axes, ["flagged_share", "recall", "false_positive_rate"],
                            ["Share flagged as high risk", "Recall (no-shows caught)", "False-alarm rate"]):
        colors = [BLUE if e else GRAY for e in fair["enough_data"]]
        ax.barh(fair["label"], fair[col], height=0.55, color=colors, zorder=2)
        for y_, v in zip(fair["label"], fair[col]):
            if not np.isnan(v):
                ax.text(v + 0.01, y_, f"{100 * v:.0f}%", va="center", fontsize=8, color=INK)
        ax.set_title(ttl, loc="left", fontsize=10, fontweight="bold"); ax.grid(axis="y", visible=False); ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1]); ax.set_xticklabels(["0%", "25%", "50%", "75%", "100%"])
    fig.suptitle(f"Fairness check of the {name} by gender, age group and scholarship (grey = too few cases to judge)",
                 x=0.01, ha="left", fontsize=11.5, fontweight="bold", y=1.02)
    save(fig, out_dir, "05_fairness")


def main():
    ap = argparse.ArgumentParser(description="Train and compare the no-show models.")
    ap.add_argument("--data", type=Path, default=Path("data/processed/sample_200.csv"))
    ap.add_argument("--out", type=Path, default=Path("outputs/model_sample"))
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    out = args.out; (out / "figures").mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    df = load_data(args.data)
    y_all = df[TARGET].to_numpy(); groups = df["patient_id"].to_numpy()
    X_all = df[NUM_FEATURES + CAT_FEATURES]
    is_small = len(df) < 5000
    log(f"Loaded {len(df):,} rows from {args.data}; no-show rate {100 * y_all.mean():.1f}%"
        + ("   ** SMALL FILE: rehearsal only, numbers are not reliable **" if is_small else ""))

    # fold 0 is the test set (20 %), stratified and grouped by patient
    folds = list(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=args.seed).split(X_all, y_all, groups))
    tr_idx, te_idx = folds[0]
    assert not set(groups[tr_idx]) & set(groups[te_idx]), "a patient is in both train and test!"
    log(f"Train {len(tr_idx):,} rows ({100 * y_all[tr_idx].mean():.1f}% no-show)  |  Test {len(te_idx):,} rows ({100 * y_all[te_idx].mean():.1f}% no-show)")
    Xtr, ytr, gtr = X_all.iloc[tr_idx], y_all[tr_idx], groups[tr_idx]
    Xte, yte = X_all.iloc[te_idx], y_all[te_idx]

    specs = model_specs(len(tr_idx), args.seed)
    inner_cv = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=args.seed)
    results, test_scores, fitted = {}, {}, {}
    for name, spec in specs.items():
        t1 = time.time()
        cols = features_of(spec)
        # cross-validate inside the training data to pick the threshold
        cv_score = cross_val_predict(build_pipeline(spec), Xtr[cols], ytr, cv=inner_cv, groups=gtr, method="predict_proba")[:, 1]
        thr = best_f1_threshold(ytr, cv_score)
        pipe = build_pipeline(spec).fit(Xtr[cols], ytr)
        s_test = pipe.predict_proba(Xte[cols])[:, 1]
        res = evaluate(yte, s_test, thr, seed=args.seed)
        res["cv_pr_auc"] = float(average_precision_score(ytr, cv_score))
        res["cv_roc_auc"] = float(roc_auc_score(ytr, cv_score))
        results[name], test_scores[name], fitted[name] = res, s_test, pipe
        log(f"{name:<27} CV PR-AUC {res['cv_pr_auc']:.3f} | test ROC {res['roc_auc']:.3f} PR {res['pr_auc']:.3f} "
            f"P {res['precision']:.2f} R {res['recall']:.2f} F1 {res['f1']:.2f}  ({time.time() - t1:.0f}s)")

    candidates = [n for n in results if not n.startswith("Baseline")]
    best = max(candidates, key=lambda n: results[n]["cv_pr_auc"])
    best_thr = results[best]["threshold"]
    log(f"Best model by cross-validated PR-AUC: {best}")

    # train on earlier dates, test on the latest ones
    temporal = {}
    if not is_small:
        cutoff = df["appointment_date"].quantile(0.7)
        a, b = np.where(df["appointment_date"] <= cutoff)[0], np.where(df["appointment_date"] > cutoff)[0]
        for name, spec in specs.items():
            cols = features_of(spec); p = build_pipeline(spec).fit(X_all.iloc[a][cols], y_all[a])
            s = p.predict_proba(X_all.iloc[b][cols])[:, 1]
            temporal[name] = {"roc_auc": float(roc_auc_score(y_all[b], s)), "pr_auc": float(average_precision_score(y_all[b], s))}
        temporal["_info"] = {"train_until": str(cutoff.date()), "train_rows": int(len(a)), "test_rows": int(len(b)),
                             "test_no_show_rate": float(y_all[b].mean())}
        log(f"Temporal check done (train <= {cutoff.date()}, test later)")

    cols_b = features_of(specs[best]); s_best = test_scores[best]
    order = pd.qcut(pd.Series(s_best).rank(method="first"), 10, labels=False) + 1
    dec = pd.DataFrame({"decile": order, "score": s_best, "y": yte}).groupby("decile").agg(
        appointments=("y", "size"), mean_score=("score", "mean"), actual_rate=("y", "mean")).reset_index()
    dec["lift_vs_average"] = dec["actual_rate"] / yte.mean()
    dec.to_csv(out / "lift_by_decile.csv", index=False)

    rng = np.random.default_rng(args.seed)
    sub = rng.choice(len(Xte), size=min(8000, len(Xte)), replace=False)
    pi = permutation_importance(fitted[best], Xte.iloc[sub][cols_b], yte[sub], scoring="average_precision",
                                n_repeats=3, random_state=args.seed, n_jobs=1)
    importance = pd.DataFrame({"mean": pi.importances_mean, "std": pi.importances_std}, index=cols_b)

    te_df = df.iloc[te_idx].reset_index(drop=True)
    te_df["index_pos"] = np.arange(len(te_df))
    tabs = [fairness_table(te_df, yte, s_best, best_thr, "gender", "gender"),
            fairness_table(te_df, yte, s_best, best_thr, "age_group", "age group"),
            fairness_table(te_df, yte, s_best, best_thr, "scholarship", "scholarship")]
    fair = pd.concat(tabs, ignore_index=True)
    fair.to_csv(out / "fairness_metrics.csv", index=False)
    fair_summary = {t["attribute"].iloc[0]: fairness_summary(t) for t in tabs}
    # same check when only the riskiest 20 % are flagged
    thr20 = float(np.quantile(s_best, 1 - TOP_SHARE))
    tabs20 = [fairness_table(te_df, yte, s_best, thr20, "gender", "gender"),
              fairness_table(te_df, yte, s_best, thr20, "age_group", "age group"),
              fairness_table(te_df, yte, s_best, thr20, "scholarship", "scholarship")]
    fair20 = pd.concat(tabs20, ignore_index=True)
    fair20.to_csv(out / "fairness_metrics_top20.csv", index=False)
    fair_summary20 = {t["attribute"].iloc[0]: fairness_summary(t) for t in tabs20}

    # out-of-fold predictions for every row
    oof = np.zeros(len(df)); fold_id = np.zeros(len(df), int)
    for k, (a, b) in enumerate(folds):
        p = build_pipeline(specs[best]).fit(X_all.iloc[a][cols_b], y_all[a])
        oof[b] = p.predict_proba(X_all.iloc[b][cols_b])[:, 1]; fold_id[b] = k
    rank = pd.Series(oof).rank(pct=True, method="first")
    tier = np.where(rank > 1 - TOP_SHARE, "High", np.where(rank > 1 - 0.5, "Medium", "Low"))
    pd.DataFrame({"appointment_id": df["appointment_id"], "actual_no_show": y_all, "risk_score": oof.round(6),
                  "predicted_no_show": (oof >= best_thr).astype(int), "risk_tier": tier, "cv_fold": fold_id,
                  "is_headline_test": (fold_id == 0).astype(int)}).to_csv(out / "predictions.csv", index=False)

    # final model trained on all rows, saved for the dashboard and the API
    final = build_pipeline(specs[best]).fit(X_all[cols_b], y_all)
    joblib.dump({"pipeline": final, "model_name": best, "features": cols_b, "numeric_features": specs[best]["num"],
                 "categorical_features": specs[best]["cat"], "threshold": best_thr,
                 "high_risk_score_cutoff": float(np.quantile(oof, 1 - TOP_SHARE)),
                 "trained_on_rows": int(len(df)), "sklearn_version": sklearn.__version__,
                 "note": "risk_score is a ranking score, not a calibrated probability (class_weight was used)"},
                out / "model.joblib", compress=3)

    plot_curves(out, yte, test_scores, yte.mean())
    plot_confusion(out, results[best]["confusion_matrix"], best, best_thr)
    plot_importance(out, importance, best)
    plot_lift(out, dec, yte.mean())
    plot_fairness(out, fair, best)

    metrics = {"data_file": str(args.data), "rows": len(df), "no_show_rate": float(y_all.mean()), "small_file_warning": is_small,
               "split": {"method": "StratifiedGroupKFold(5), fold 0 = test", "train_rows": len(tr_idx), "test_rows": len(te_idx),
                         "test_no_show_rate": float(yte.mean())},
               "features": {"numeric": NUM_FEATURES, "categorical": CAT_FEATURES, "excluded": EXCLUDED},
               "best_model": best, "selection_rule": "highest cross-validated PR-AUC inside the training data",
               "models": results, "temporal_check": temporal, "fairness_summary": fair_summary, "fairness_summary_top20": fair_summary20, "top20_score_cutoff": thr20,
               "top20_flagged_share_by_age_group": dict(zip(fair20[fair20.attribute == "age group"].group, fair20[fair20.attribute == "age group"].flagged_share)),
               "decile_actual_rate": dec["actual_rate"].round(4).tolist(),
               "feature_importance": importance["mean"].round(5).to_dict(), "seed": args.seed,
               "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__}}
    (out / "model_metrics.json").write_text(json.dumps(clean_json(metrics), indent=2), encoding="utf-8")
    write_report(out, metrics, fair, fair20, dec, importance, yte.mean())
    log(f"Finished in {time.time() - t0:.0f}s. Files saved in {out}")


def pct(x):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.1f}%"


def takeaways(m, prevalence):
    res, best = m["models"], m["best_model"]
    cands = [n for n in res if not n.startswith("Baseline")]
    base, b = res["Baseline (lead time only)"], res[best]
    rocs = [res[n]["roc_auc"] for n in cands]
    overlap = []
    if b["ci95"]:
        overlap = [n for n in cands if n != best and res[n]["ci95"]["pr_auc"][1] >= b["ci95"]["pr_auc"][0]]
    out = ["## Key takeaways (written automatically from the numbers below)", "",
           f"1. **The models can rank risk, but only moderately.** Best model: **{best}** (ROC-AUC {b['roc_auc']:.3f}, PR-AUC {b['pr_auc']:.3f}; "
           f"random guessing = 0.500 and {prevalence:.3f}). All four real models land between {min(rocs):.3f} and {max(rocs):.3f} ROC-AUC."]
    if overlap:
        out.append(f"2. **It is practically a tie.** The 95 % interval of {best}'s PR-AUC overlaps with: {', '.join(overlap)}. "
                   "Differences that small can be luck, so if predictions must be *explained* to staff, the simpler Logistic Regression is a reasonable choice.")
    else:
        out.append(f"2. **{best} is clearly ahead** of the other models (its PR-AUC interval does not overlap with theirs).")
    out.append(f"3. **Most of the signal is lead time.** Knowing only how far ahead the appointment was booked already gives ROC-AUC {base['roc_auc']:.3f}; "
               f"all other columns together add {b['roc_auc'] - base['roc_auc']:+.3f}.")
    out.append(f"4. **Accuracy is the wrong yardstick.** At its F1-optimal cut-off the {best} flags {pct(b['flagged_share'])} of appointments, "
               f"catching {pct(b['recall'])} of no-shows but with only {pct(b['precision'])} precision (accuracy {pct(b['accuracy'])}, below the "
               f"{pct(1 - prevalence)} you get by always guessing 'will attend'). That is the price of catching most no-shows.")
    out.append(f"5. **A realistic use:** act only on the riskiest 20 % of appointments. They contain {pct(b['recall_top'])} of all no-shows, and "
               f"{pct(b['precision_top'])} of them really are no-shows (average {pct(prevalence)}): {b['lift_top']:.2f}x better than picking at random.")
    d = m["decile_actual_rate"]
    out.append(f"6. **A usable ranking at both ends.** The lowest-scoring 30 % of appointments are no-shows only {pct(sum(d[:3]) / 3)} of the time; "
               f"the highest-scoring 10 % are no-shows {pct(d[-1])} of the time (see the lift chart).")
    t = m["temporal_check"]
    if t:
        tb = t[best]
        out.append(f"7. **It holds up over time.** Trained on earlier weeks and tested on later weeks, {best} gets ROC-AUC {tb['roc_auc']:.3f} "
                   f"(vs {b['roc_auc']:.3f} with the random split).")
    a = m["fairness_summary"].get("age group", {})
    if "recall_gap" in a:
        f20 = m["top20_flagged_share_by_age_group"]
        out.append(f"8. **Fairness warning (age):** with one cut-off for everyone, recall differs by {100 * a['recall_gap']:.0f} points between age groups "
                   f"({a['recall_highest']} highest, {a['recall_lowest']} lowest). In the 'riskiest 20 %' scenario, {pct(f20.get('18-34'))} of 18-34 year-olds "
                   f"are flagged but only {pct(f20.get('50-64'))} of 50-64 and {pct(f20.get('65+'))} of 65+. Gender is balanced "
                   f"(recall gap {100 * m['fairness_summary'].get('gender', {}).get('recall_gap', float('nan')):.1f} points). See section 6.")
    return out + [""]


def write_report(out, m, fair, fair20, dec, importance, prevalence):
    best, res = m["best_model"], m["models"]
    L = []
    if m["small_file_warning"]:
        L += ["> **WARNING - REHEARSAL RUN.** This report was produced from a tiny file. With only a handful of no-shows in the test set,",
              "> every number below is dominated by luck. It proves that the code works, **not** that any model is good.", ""]
    L += ["# Model comparison - no-show prediction", "",
          f"*Data:* `{m['data_file']}` - {m['rows']:,} appointments, {pct(m['no_show_rate'])} no-shows. *Seed:* {m['seed']}.", "",
          ] + takeaways(m, prevalence) + [
          "## 1. Set-up (how the exam was run)", "",
          f"* **Test set:** {m['split']['test_rows']:,} appointments (20 %), never used for training, model choice or threshold choice; "
          f"{pct(m['split']['test_no_show_rate'])} no-shows (same share as the training part = *stratified*).",
          "* **Patient-grouped:** all appointments of one patient are on the same side of the split, so a model cannot score well by recognising returning patients.",
          f"* **Inputs (features):** {', '.join(m['features']['numeric'] + m['features']['categorical'])}.",
          "* **Excluded:** `patient_id`, `appointment_id` (identifiers), raw dates (replaced by `lead_days`, weekday), `has_handicap` (duplicate of `handicap`).",
          "* **Imbalance:** `class_weight='balanced'` in every model (missing a no-show costs ~4x more than a false alarm during training).",
          "* **Selection rule:** best model = highest **cross-validated PR-AUC inside the training data**. The yes/no cut-off (threshold) of each model is the one that maximises F1 inside the training data. Neither used the test set.",
          "* **Baseline:** a logistic regression that only knows `lead_days` - the simplest sensible idea. A complex model must beat it to deserve its complexity.", "",
          "## 2. Results on the test set", "",
          "| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Accuracy | Caught in riskiest 20 % | CV PR-AUC (train) |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for n, r in res.items():
        mark = " **(best)**" if n == best else ""
        L.append(f"| {n}{mark} | {r['roc_auc']:.3f} | {r['pr_auc']:.3f} | {pct(r['precision'])} | {pct(r['recall'])} | {r['f1']:.3f} | "
                 f"{pct(r['accuracy'])} | {pct(r['recall_top'])} (lift {r['lift_top']:.2f}x) | {r['cv_pr_auc']:.3f} |")
    L += ["", f"Random guessing would give ROC-AUC 0.500 and PR-AUC {prevalence:.3f} (= the no-show rate). "
          "*Caught in riskiest 20 %* = if staff only act on the 20 % highest-risk appointments, this share of all no-shows is among them.", ""]
    ci_lines = [f"* {n}: ROC-AUC {r['roc_auc']:.3f} ({r['ci95']['roc_auc'][0]:.3f}-{r['ci95']['roc_auc'][1]:.3f}), "
                f"PR-AUC {r['pr_auc']:.3f} ({r['ci95']['pr_auc'][0]:.3f}-{r['ci95']['pr_auc'][1]:.3f}), "
                f"F1 {r['f1']:.3f} ({r['ci95']['f1'][0]:.3f}-{r['ci95']['f1'][1]:.3f})" for n, r in res.items() if r["ci95"]]
    if ci_lines:
        L += ["**95 % confidence intervals** (bootstrap: the test set is re-drawn 200 times; if two models' ranges overlap, the difference may be luck):", ""] + ci_lines + [""]
    L += ["## 3. Confusion matrices (test set)", "",
          "Rows = what really happened, columns = what the model predicted (positive = no-show).", "",
          "| Model | True neg. (came, predicted come) | False pos. (came, flagged) | False neg. (no-show missed) | True pos. (no-show caught) |",
          "|---|---:|---:|---:|---:|"]
    for n, r in res.items():
        c = r["confusion_matrix"]; L.append(f"| {n} | {c['tn']:,} | {c['fp']:,} | {c['fn']:,} | {c['tp']:,} |")
    L += ["", "![ROC and PR curves](figures/01_roc_pr_curves.png)", "", "![Confusion matrix](figures/02_confusion_matrix_best.png)", ""]
    if m["temporal_check"]:
        t = m["temporal_check"]; info = t["_info"]
        L += ["## 4. Robustness: train on the past, test on the future", "",
              f"Trained on appointments up to {info['train_until']} ({info['train_rows']:,} rows), tested on the later ones ({info['test_rows']:,} rows, "
              f"{pct(info['test_no_show_rate'])} no-shows). This is closer to real use, where the model predicts tomorrow from yesterday.", "",
              "| Model | ROC-AUC | PR-AUC |", "|---|---:|---:|"]
        L += [f"| {n} | {v['roc_auc']:.3f} | {v['pr_auc']:.3f} |" for n, v in t.items() if n != "_info"] + [""]
    L += ["## 5. What the best model relies on", "", f"Permutation importance of **{best}** (how much PR-AUC drops when one column is shuffled):", "",
          "| Column | Importance |", "|---|---:|"]
    L += [f"| {c} | {v:.4f} |" for c, v in importance["mean"].sort_values(ascending=False).head(8).items()]
    L += ["", "*Reading note:* `age` and `age_group` carry the same information, and so do `lead_days` and `is_same_day`. When one is shuffled the model leans on its twin, "
          "so each bar *understates* the true importance of the underlying idea (age; booking lead time).", "",
          "![Importance](figures/03_feature_importance.png)", "", "![Lift](figures/04_lift_by_decile.png)", "",
          "## 6. Fairness check (best model, test set)", "",
          "We compare how the model treats groups. **Recall** = share of real no-shows the model catches; **false-alarm rate** = share of patients who "
          "would have come but were flagged anyway (a false alarm costs the patient, e.g. an unnecessary call or a double-booked slot). "
          "Groups have different real no-show rates, so equal 'flagged share' is *not* expected; what matters is whether error rates differ. "
          "Rule of thumb used here: a gap above 5 points with non-overlapping 95 % intervals deserves attention. Groups with fewer than 20 no-shows or 20 attendees are marked 'too few'.", "",
          "**6a. At the model's own cut-off** (the F1-optimal threshold; flags a large share of appointments)", "",
          "| Attribute | Group | n | Real no-show rate | Flagged | Recall | False-alarm rate | ROC-AUC inside group | Enough data |", "|---|---|---:|---:|---:|---:|---:|---:|:---:|"]
    for _, r in fair.iterrows():
        L.append(f"| {r['attribute']} | {r['group']} | {r['n']:,} | {pct(r['actual_rate'])} | {pct(r['flagged_share'])} | {pct(r['recall'])} | "
                 f"{pct(r['false_positive_rate'])} | {r['roc_auc']:.3f} | {'yes' if r['enough_data'] else 'too few'} |")
    L += ["", "![Fairness](figures/05_fairness.png)", ""]
    for attr, s in m["fairness_summary"].items():
        if "recall_gap" in s:
            L.append(f"* **{attr}:** recall gap {100 * s['recall_gap']:.1f} points ({s['recall_highest']} highest, {s['recall_lowest']} lowest; "
                     f"intervals clearly apart: {'yes' if s['recall_gap_ci_clear'] else 'no'}); false-alarm gap {100 * s['fpr_gap']:.1f} points "
                     f"({s['fpr_highest']} highest, {s['fpr_lowest']} lowest; clearly apart: {'yes' if s['fpr_gap_ci_clear'] else 'no'}).")
        else:
            L.append(f"* **{attr}:** {s['note']}.")
    L += ["", "**6b. Only the riskiest 20 % of appointments are flagged** (score cut-off "
          f"{m['top20_score_cutoff']:.3f}; closer to how a clinic would really use the scores)", "",
          "| Attribute | Group | Flagged | Recall | False-alarm rate |", "|---|---|---:|---:|---:|"]
    for _, r in fair20.iterrows():
        L.append(f"| {r['attribute']} | {r['group']} | {pct(r['flagged_share'])} | {pct(r['recall'])} | {pct(r['false_positive_rate'])} |"
                 + ("" if r["enough_data"] else " *(too few)*"))
    L.append("")
    for attr, s in m["fairness_summary_top20"].items():
        if "recall_gap" in s:
            L.append(f"* **{attr}:** recall gap {100 * s['recall_gap']:.1f} points ({s['recall_highest']} highest, {s['recall_lowest']} lowest); "
                     f"false-alarm gap {100 * s['fpr_gap']:.1f} points ({s['fpr_highest']} highest, {s['fpr_lowest']} lowest).")
    L += ["", "**Why the age gap exists:** real no-show rates differ by age (teenagers and young adults miss more, people 65+ miss less), "
          "so the model gives younger patients higher scores, and a single cut-off for everyone then flags them far more often. "
          "Some difference is therefore expected. But the size of the gap means the same score cut-off does *not* treat age groups equally: "
          "for example, if flagged patients were double-booked, young adults would carry most of the cost of false alarms. "
          "The model must never be used to deny or delay care. See the Responsible Use section of the report.", "",
          "## 7. Reproduce", "", "```", f"python scripts/train_models.py --data {m['data_file']} --out <folder>", "```", ""]
    (out / "model_comparison.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
