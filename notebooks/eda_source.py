# %% [markdown]
# # Exploratory Data Analysis (EDA) — Healthcare Appointment No-Show
#
# **Goal:** understand *which appointments are missed* before we build prediction models (Task 3).
#
# **How to read this notebook (beginner-friendly):**
# * A *notebook* is a document made of **cells**. Text cells (like this one) explain; code cells calculate and draw.
# * Every chart has a title that states the finding, and every result is followed by a plain-English reading.
# * **no-show rate** = missed appointments ÷ all appointments. `no_show = 1` means the patient did **not** come.
#
# **Data:** `data/processed/clean_appointments.csv` (produced by `scripts/clean_data.py`, rules in `docs/cleaning_rules.md`).

# %% [markdown]
# ## 1. Setup — load the tools and the data
# `pandas` handles tables, `numpy` handles numbers, `matplotlib` draws charts and `scipy` runs statistical tests.

# %%
import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")

# Find the project folder whether the notebook is opened from /notebooks or from the main folder.
ROOT = Path.cwd().parent if Path.cwd().name == "notebooks" else Path.cwd()
FIG_DIR = ROOT / "outputs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Chart style: validated 2-colour palette (colour-blind safe), quiet grid, thin marks.
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, GRID, SURFACE, GRAY = "#0b0b0b", "#52514e", "#e6e5e1", "#fcfcfb", "#8a8985"
plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "text.color": INK, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.edgecolor": GRID, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "axes.spines.top": False, "axes.spines.right": False,
    "axes.spines.left": False, "font.size": 10, "figure.dpi": 100,
})

df = pd.read_csv(ROOT / "data" / "processed" / "clean_appointments.csv",
                 dtype={"patient_id": str}, parse_dates=["appointment_date", "scheduled_at"])
OVERALL = 100 * df["no_show"].mean()
print(f"Rows: {len(df):,}   Columns: {df.shape[1]}   Overall no-show rate: {OVERALL:.2f}%")

# %% [markdown]
# ## 2. Helper functions (reusable building blocks)
# * `rate_table` — for any column, counts appointments and no-shows per group and gives the no-show rate with a
#   **95 % confidence interval** (the range the true rate probably lies in; small groups → wide range).
# * `bar_rate` — draws the standard bar chart used below.

# %%
def wilson(k, n, z=1.96):
    """95% confidence interval for a proportion (Wilson method; works well for small groups)."""
    k, n = np.asarray(k, float), np.asarray(n, float)
    p = k / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return centre - half, centre + half


def rate_table(data, by, order=None):
    t = data.groupby(by, observed=True).agg(appointments=("no_show", "size"), no_shows=("no_show", "sum"))
    t["rate_pct"] = 100 * t["no_shows"] / t["appointments"]
    lo, hi = wilson(t["no_shows"], t["appointments"])
    t["ci_low"], t["ci_high"] = 100 * lo, 100 * hi
    return t.reindex(order) if order is not None else t


def save_fig(fig, name):
    fig.savefig(FIG_DIR / f"{name}.png", dpi=150, bbox_inches="tight")


def bar_rate(t, title, subtitle, name, highlight=None, xlabel="", ylim=None):
    """Vertical bars of no-show rate with CI whiskers, value labels and an 'overall' reference line."""
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    x = np.arange(len(t))
    colors = [ORANGE if lab == highlight else BLUE for lab in t.index]
    ax.bar(x, t["rate_pct"], width=0.55, color=colors, zorder=2)
    ax.errorbar(x, t["rate_pct"], yerr=[t["rate_pct"] - t["ci_low"], t["ci_high"] - t["rate_pct"]],
                fmt="none", ecolor=INK2, elinewidth=1, capsize=0, zorder=3)
    for xi, (r, hi, n) in enumerate(zip(t["rate_pct"], t["ci_high"], t["appointments"])):
        ax.text(xi, hi + 0.6, f"{r:.1f}%", ha="center", va="bottom", fontsize=9, color=INK)
        ax.text(xi, -0.2, f"n={n:,}", ha="center", va="top", fontsize=7.5, color=INK2)
    ax.axhline(OVERALL, color=GRAY, lw=1, zorder=1)
    ax.text(-0.45, OVERALL + 0.4, f"overall {OVERALL:.1f}%", ha="left", va="bottom", fontsize=8, color=INK2)
    ax.set_xticks(x)
    ax.set_xticklabels([str(i) for i in t.index], fontsize=9)
    ax.tick_params(axis="x", pad=14)
    ax.set_ylabel("No-show rate (%)")
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(*(ylim or (0, max(t["ci_high"]) * 1.18)))
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold", pad=22)
    ax.text(0, 1.04, subtitle, transform=ax.transAxes, fontsize=9, color=INK2)
    save_fig(fig, name)
    return fig

# %% [markdown]
# ## 3. First look at the data

# %%
df.head()

# %%
print("Column types:"); print(df.dtypes.to_string())
print("\nMissing values in the whole table:", int(df.isna().sum().sum()))
df[["age", "lead_days", "prev_appointments", "prev_no_shows"]].describe().round(1)

# %% [markdown]
# **Reading it:** no missing values (the cleaning step already handled the problem rows). The median patient is 37
# years old and most appointments are booked only a few days ahead, but `lead_days` goes up to about 179 days, so
# the distribution is very skewed (a few appointments were booked months in advance).

# %% [markdown]
# ## 4. The target — how imbalanced is it?

# %%
counts = df["no_show"].value_counts().sort_index()
fig, ax = plt.subplots(figsize=(6.5, 2.2))
ax.barh(["Attended", "No-show"], [counts[0], counts[1]], height=0.45, color=[BLUE, ORANGE], zorder=2)
for i, v in enumerate([counts[0], counts[1]]):
    ax.text(v + 800, i, f"{v:,}  ({100 * v / len(df):.1f}%)", va="center", fontsize=9, color=INK)
ax.set_xlim(0, 125000); ax.grid(axis="y", visible=False)
ax.set_title("About 1 in 5 appointments is missed", loc="left", fontsize=12, fontweight="bold")
ax.set_xlabel("Appointments")
save_fig(fig, "01_target_balance")
plt.show()

# %% [markdown]
# **Reading it:** the classes are **imbalanced** (80 / 20). A lazy model that always predicts "will attend" would be
# 80 % accurate and completely useless. That is why Task 3 uses `class_weight`, recall, PR-AUC and F1 instead of accuracy alone.

# %% [markdown]
# ## 5. Who misses appointments?
# ### 5.1 Age

# %%
AGE_ORDER = ["0-12", "13-17", "18-34", "35-49", "50-64", "65+"]
t_age = rate_table(df, "age_group", AGE_ORDER)
bar_rate(t_age, "Teenagers and young adults miss the most; people 50+ the least",
         "No-show rate by age group (whiskers = 95% confidence interval)", "02_noshow_by_age_group",
         highlight="13-17", xlabel="Age group (years)")
plt.show()
t_age.round(2)

# %% [markdown]
# **Reading it:** the 13–17 group (26.6 %) misses about 1.7 times as often as the 65+ group (15.5 %). The whiskers are
# tiny because every group has thousands of appointments, so these differences are real, not luck.

# %% [markdown]
# ### 5.2 How far ahead the appointment was booked (`lead_days`)

# %%
LEAD_ORDER = ["Same day", "1-3 days", "4-7 days", "8-14 days", "15-30 days", "31+ days"]
df["lead_bucket"] = pd.cut(df["lead_days"], bins=[-1, 0, 3, 7, 14, 30, 10_000], labels=LEAD_ORDER).astype(str)
t_lead = rate_table(df, "lead_bucket", LEAD_ORDER)
bar_rate(t_lead, "The longer the wait, the more no-shows: same-day visits are missed only about 5%",
         "No-show rate by days between booking and visit", "03_noshow_by_lead_time",
         highlight="Same day", xlabel="Days between booking and appointment")
plt.show()
t_lead.round(2)

# %% [markdown]
# **Reading it:** this is the **strongest pattern in the data**. Someone who books for today almost always comes
# (about 5 % miss); someone who booked more than two weeks earlier misses about one time in three. Plausible reasons: plans
# change, people forget, or the problem goes away. The data cannot tell us which.

# %% [markdown]
# ### 5.3 Day of the week

# %%
DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
t_day = rate_table(df[df["appointment_weekday"].isin(DAY_ORDER)], "appointment_weekday", DAY_ORDER)
bar_rate(t_day, "The weekday matters very little (19–21%)",
         "No-show rate by weekday (Saturday excluded: only 39 appointments)", "04_noshow_by_weekday",
         xlabel="Day of the week of the appointment")
plt.show()
t_day.round(2)

# %% [markdown]
# **Reading it:** Friday (21.2 %) is the highest and Thursday (19.4 %) the lowest. The gap is under 2 percentage
# points, so weekday is a weak predictor on its own.

# %% [markdown]
# ### 5.4 SMS reminders — a trap to avoid
# At first glance, patients who **received an SMS missed more**. Does the SMS *cause* no-shows? Let us check.

# %%
t_sms = rate_table(df, "sms_received")
t_sms.index = ["No SMS", "SMS received"]
print(t_sms.round(2).to_string())
print("\nWhen are SMS reminders sent? Share of appointments with an SMS, by lead time:")
sms_share = (df.groupby("lead_bucket")["sms_received"].mean().reindex(LEAD_ORDER) * 100).round(1)
print(sms_share.to_string())

# %% [markdown]
# **Reading it:** **no SMS is sent for same-day bookings and almost none for 1-3 days**. About 60 % of appointments
# booked 4+ days ahead get an SMS. SMS reminders therefore go to appointments booked far ahead, and those are the
# ones people miss most anyway. So the SMS group is *not comparable* with the non-SMS group. The fair comparison is
# **within the same lead-time group**:

# %%
rows = []
for b in LEAD_ORDER:
    for s in (0, 1):
        sub = df[(df["lead_bucket"] == b) & (df["sms_received"] == s)]
        if len(sub) >= 200:                         # skip groups too small to be reliable
            lo, hi = wilson(sub["no_show"].sum(), len(sub))
            rows.append((b, s, len(sub), 100 * sub["no_show"].mean()))
fair = pd.DataFrame(rows, columns=["lead_bucket", "sms", "n", "rate"])
fig, ax = plt.subplots(figsize=(8, 4.2))
w = 0.36
for s, col, lab in ((0, BLUE, "No SMS"), (1, ORANGE, "SMS received")):
    d = fair[fair["sms"] == s].set_index("lead_bucket").reindex(LEAD_ORDER)
    xs = np.arange(len(LEAD_ORDER)) + (-w / 2 if s == 0 else w / 2)
    ax.bar(xs, d["rate"], width=w - 0.03, color=col, label=lab, zorder=2)
    for xi, r in zip(xs, d["rate"]):
        if not np.isnan(r):
            ax.text(xi, r + 0.5, f"{r:.0f}", ha="center", fontsize=8, color=INK)
ax.set_xticks(np.arange(len(LEAD_ORDER))); ax.set_xticklabels(LEAD_ORDER, fontsize=9)
ax.set_ylabel("No-show rate (%)"); ax.grid(axis="x", visible=False)
ax.set_title("Compared fairly, patients with an SMS miss LESS, not more",
             loc="left", fontsize=12, fontweight="bold", pad=22)
ax.text(0, 1.04, "No-show rate by lead time and SMS status (groups with < 200 appointments omitted)",
        transform=ax.transAxes, fontsize=9, color=INK2)
ax.legend(frameon=False, loc="upper left", ncol=2, bbox_to_anchor=(0.0, 0.99))
save_fig(fig, "05_sms_vs_lead_time")
plt.show()
fair.pivot(index="lead_bucket", columns="sms", values="rate").reindex(LEAD_ORDER).round(1).rename(columns={0: "No SMS", 1: "SMS"})

# %% [markdown]
# **Reading it:** the picture **flips**. In *every* lead-time group, patients who got an SMS missed *less* (e.g.
# 29.8 % vs 36.9 % for 15-30 days; 3 to 7 points lower). The raw gap (27.6 % vs 16.7 %, SMS looks worse) was a
# **confounding effect** (this reversal is known as *Simpson's paradox*): SMS and long waiting time go together.
# **Never write "SMS causes no-shows" in the report.** But also be careful not to claim the SMS *works*: this is
# observational data, not an experiment, and the clinic may send SMS to a different kind of patient (we do not know
# the sending rule). Safe wording: "among appointments booked the same number of days ahead, those with an SMS
# were missed less often".

# %% [markdown]
# ### 5.5 Patient history — previous no-shows

# %%
df["prev_no_show_group"] = df["prev_no_shows"].clip(upper=3).map({0: "0", 1: "1", 2: "2", 3: "3+"})
PREV_ORDER = ["0", "1", "2", "3+"]
t_prev = rate_table(df, "prev_no_show_group", PREV_ORDER)
bar_rate(t_prev, "Patients who missed before are far more likely to miss again",
         "No-show rate by number of earlier missed appointments (counted before the visit day, no leakage)",
         "06_noshow_by_prev_no_shows", highlight="3+", xlabel="Earlier no-shows of the same patient")
plt.show()
t_prev.round(2)

# %% [markdown]
# **Reading it:** 19 % for patients with a clean record, then 25 %, 28 % and 40 % for patients with 1, 2 and 3 or
# more earlier misses. It is a real signal and it is safe to use because it only counts events that had already
# happened. **Caveats:** only 3.3 % of appointments belong to patients with 2+ earlier misses, and the dataset covers
# only ~6 weeks, so most patients have little history.

# %% [markdown]
# ### 5.6 Neighbourhood

# %%
t_nb = rate_table(df, "neighbourhood")
t_nb = t_nb[t_nb["appointments"] >= 200].sort_values("rate_pct")
low, high = t_nb.head(8), t_nb.tail(8)
fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharex=True)
for ax, part, col, ttl in ((axes[0], low, BLUE, "Lowest 8"), (axes[1], high, ORANGE, "Highest 8")):
    ax.barh(part.index.str.title(), part["rate_pct"], height=0.55, color=col, zorder=2)
    for i, (r, n) in enumerate(zip(part["rate_pct"], part["appointments"])):
        ax.text(r + 0.3, i, f"{r:.1f}%  (n={n:,})", va="center", fontsize=8, color=INK)
    ax.axvline(OVERALL, color=GRAY, lw=1, zorder=1)
    ax.set_title(ttl, loc="left", fontsize=10, color=INK2); ax.grid(axis="y", visible=False)
    ax.set_xlabel("No-show rate (%)")
axes[0].set_xlim(0, 40)
fig.suptitle(f"Neighbourhood spread is wide: from about {low['rate_pct'].min():.0f}% to {high['rate_pct'].max():.0f}%",
             x=0.01, y=1.02, ha="left", fontsize=12, fontweight="bold")
fig.text(0.01, 0.93, f"{len(t_nb)} neighbourhoods with at least 200 appointments; grey line = overall {OVERALL:.1f}%",
         fontsize=9, color=INK2)
fig.tight_layout(rect=(0, 0, 1, 0.9))
save_fig(fig, "07_noshow_by_neighbourhood")
plt.show()

# %% [markdown]
# **Reading it:** the lowest neighbourhoods are near 15 % and the highest near 29 %, against 20.2 % overall. Be careful: the
# neighbourhood is where the *clinic* is, not necessarily where the patient lives, and no map data is available,
# so we use bars instead of a map. Small neighbourhoods are excluded because their rates would be unreliable.

# %% [markdown]
# ### 5.7 Gender, social support and health conditions

# %%
factors = {"Gender (male vs female)": df["gender"].eq("M").astype(int), "Scholarship (welfare programme)": df["scholarship"],
           "Hypertension": df["hypertension"], "Diabetes": df["diabetes"], "Alcoholism": df["alcoholism"],
           "Any handicap": df["has_handicap"]}
rows = []
for label, flag in factors.items():
    for v in (0, 1):
        m = flag == v
        rows.append((label, v, m.sum(), 100 * df.loc[m, "no_show"].mean()))
f = pd.DataFrame(rows, columns=["factor", "present", "n", "rate"])
fig, ax = plt.subplots(figsize=(8, 4.2))
ypos = np.arange(len(factors))[::-1]
for v, col, lab in ((0, BLUE, "Factor absent (female for gender)"), (1, ORANGE, "Factor present (male for gender)")):
    d = f[f["present"] == v].set_index("factor").reindex(list(factors))
    ax.barh(ypos + (0.18 if v == 0 else -0.18), d["rate"], height=0.32, color=col, label=lab, zorder=2)
    for y, r in zip(ypos + (0.18 if v == 0 else -0.18), d["rate"]):
        ax.text(r + 0.3, y, f"{r:.1f}", va="center", fontsize=8, color=INK)
ax.set_yticks(ypos); ax.set_yticklabels(list(factors), fontsize=9)
ax.axvline(OVERALL, color=GRAY, lw=1, zorder=1); ax.grid(axis="y", visible=False)
ax.set_xlabel("No-show rate (%)"); ax.set_xlim(0, 30)
ax.set_title("Gender and alcoholism make no difference; scholarship raises and hypertension lowers the rate", loc="left",
             fontsize=12, fontweight="bold", pad=22)
ax.text(0, 1.04, "No-show rate with and without each factor (grey line = overall)", transform=ax.transAxes, fontsize=9, color=INK2)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.16), ncol=2, fontsize=8.5)
save_fig(fig, "08_noshow_by_flags")
plt.show()
f.pivot(index="factor", columns="present", values="rate").round(2).rename(columns={0: "absent", 1: "present"}).reindex(list(factors))

# %% [markdown]
# **Reading it:** gender makes no practical difference (20.3 % vs 20.0 %) and neither does alcoholism. Patients with
# hypertension or diabetes miss *less* (17.3 % and 18.0 %). A likely (but unproven) reason is that they are older and
# used to regular check-ups: **age is probably entangled with these columns** (see the correlation check below).
# Patients on a welfare scholarship miss more (23.7 % vs 19.8 %).

# %% [markdown]
# ## 6. Trend over time

# %%
df["week_start"] = df["appointment_date"] - pd.to_timedelta(df["appointment_date"].dt.weekday, unit="D")
t_week = rate_table(df, "week_start")
daily = df.groupby("appointment_date").size()
print("Appointments per day (weekdays):")
print(daily.to_string())

# %%
fig, ax = plt.subplots(figsize=(8, 3.8))
xs = np.arange(len(t_week))
ax.plot(xs, t_week["rate_pct"], color=BLUE, lw=2, marker="o", ms=6, mec=SURFACE, mew=2, zorder=3)
ax.fill_between(xs, t_week["ci_low"], t_week["ci_high"], color=BLUE, alpha=0.10, lw=0)
ax.axhline(OVERALL, color=GRAY, lw=1)
for xi, (r, n) in enumerate(zip(t_week["rate_pct"], t_week["appointments"])):
    ax.text(xi, 1.5, f"n={n:,}", ha="center", fontsize=7.5, color=INK2)
ax.set_xticks(xs); ax.set_xticklabels([d.strftime("%d %b") for d in t_week.index], fontsize=9)
ax.set_ylim(0, 30); ax.set_ylabel("No-show rate (%)"); ax.set_xlabel("Week starting (Monday)")
ax.set_title("No clear trend: the weekly rate stays between 18% and 22%", loc="left", fontsize=12, fontweight="bold", pad=22)
ax.text(0, 1.04, "Weekly no-show rate (band = 95% confidence interval; first and last weeks are partial)",
        transform=ax.transAxes, fontsize=9, color=INK2)
ax.grid(axis="x", visible=False)
save_fig(fig, "09_weekly_trend")
plt.show()
t_week.round(2)

# %% [markdown]
# **Reading it:** the rate rises a little until mid-May (21.7 %) and is lower in June (18.1 %), but the moves are
# small. The week of 23 May has far fewer appointments because the daily table shows **no appointments at all on
# 23, 26 and 27 May** (three weekdays missing): a gap in the data or a closure that we cannot explain. The first
# and last weeks are partial too. With only ~6 weeks of data, **no seasonal or long-term trend can be claimed.**

# %% [markdown]
# ## 7. Simple statistical tests
# **Why test?** A difference in a chart might be luck. A *chi-square test* asks: "if this factor had no link with
# no-shows, how surprising would this table be?" The answer is the **p-value** (small = surprising = real link).
#
# **Important beginner warning:** with 110,000 rows *almost everything* gets a tiny p-value, even trivial
# differences. So we also report **Cramér's V**, the *size* of the link: below 0.10 = negligible, 0.10–0.30 = small,
# 0.30–0.50 = medium. Judge by **V**, not by p alone. Because we run 12 tests, we require p < 0.05 / 12 = 0.004 (Bonferroni correction).

# %%
def cramers_v(table):
    chi2 = stats.chi2_contingency(table, correction=False)[0]
    n = table.values.sum()
    return np.sqrt(chi2 / (n * (min(table.shape) - 1)))

tests = {
    "Lead-time group": "lead_bucket", "Age group": "age_group", "Previous no-shows (0/1/2/3+)": "prev_no_show_group",
    "Neighbourhood": "neighbourhood", "SMS received": "sms_received", "Scholarship": "scholarship",
    "Hypertension": "hypertension", "Diabetes": "diabetes", "Alcoholism": "alcoholism", "Any handicap": "has_handicap",
    "Gender": "gender", "Weekday (Mon–Fri)": "appointment_weekday",
}
rows = []
for label, col in tests.items():
    d = df[df["appointment_weekday"].isin(DAY_ORDER)] if col == "appointment_weekday" else df
    tab = pd.crosstab(d[col], d["no_show"])
    chi2, p, dof, _ = stats.chi2_contingency(tab, correction=False)
    v = cramers_v(tab)
    size = "negligible" if v < 0.10 else "small" if v < 0.30 else "medium"
    rows.append((label, round(chi2, 1), dof, "<0.001" if p < 0.001 else f"{p:.3f}", round(v, 3), size,
                 "yes" if p < 0.05 / len(tests) else "no"))
chi_table = pd.DataFrame(rows, columns=["factor", "chi2", "dof", "p_value", "cramers_v", "effect_size", "significant (Bonferroni)"])
chi_table.sort_values("cramers_v", ascending=False).reset_index(drop=True)

# %% [markdown]
# **Reading it:** lead time is the clear winner (V ≈ 0.30, the top of the "small" band and far above the others).
# SMS comes second (V ≈ 0.13), but we saw that SMS is entangled with lead time. Age (0.08), previous no-shows (0.07)
# and neighbourhood (0.07) are next. Nine of 12 tests are "significant", yet all of them except lead time and SMS
# are *negligible* in size: exactly the warning above. Gender, alcoholism and "any handicap" are not significant.
# No single factor besides lead time is strong, so this is a **difficult prediction problem**: expect only moderate model accuracy.

# %% [markdown]
# **Numeric columns:** compare the typical values of patients who came vs. did not come (Mann-Whitney test: it
# compares the two groups without assuming a bell-curve shape, which fits our skewed data).

# %%
rows = []
for col in ["lead_days", "age", "prev_no_shows"]:
    a, b = df.loc[df["no_show"] == 0, col], df.loc[df["no_show"] == 1, col]
    u, p = stats.mannwhitneyu(a, b, alternative="two-sided")
    r_effect = 1 - 2 * u / (len(a) * len(b))              # rank-biserial effect size (-1..1)
    rows.append((col, a.median(), b.median(), round(a.mean(), 2), round(b.mean(), 2),
                 "<0.001" if p < 0.001 else f"{p:.3f}", round(abs(r_effect), 3)))
pd.DataFrame(rows, columns=["column", "median (attended)", "median (no-show)", "mean (attended)", "mean (no-show)",
                            "p_value", "effect_size_r"])

# %% [markdown]
# **Reading it:** patients who missed were booked a median of 11 days ahead vs. 2 days for those who came (a large
# gap, effect size r = 0.40). Their median age is 33 vs 38 (small effect, r = 0.09). Previous no-shows differ only
# a little (r = 0.06).
#
# **Do some columns hide each other?** Correlation (Spearman) between numeric columns and the target:

# %%
num = df[["no_show", "lead_days", "age", "prev_no_shows", "hypertension", "diabetes", "sms_received"]]
corr = num.corr(method="spearman").round(2)
corr

# %% [markdown]
# **Reading it:** `age` is strongly linked with `hypertension` (0.50) and `diabetes` (0.29), and `sms_received` is
# strongly linked with `lead_days` (0.57). Age also has a weak link to no-show (-0.06). This probably explains part
# of why the conditions *look* protective: older patients attend more. A model can use age directly; we should not
# tell a clinic that "having diabetes reduces no-shows".

# %% [markdown]
# ## 8. Five key insights
# 1. **Lead time is the strongest signal** (Cramér's V ≈ 0.30; the next best factor is far smaller). Same-day appointments
#    are missed about 5 % of the time; appointments booked more than 2 weeks ahead about 33 %. Practical idea: reminders
#    or confirmation calls for far-ahead bookings.
# 2. **Previous no-shows predict future no-shows.** 19 % → 25 % → 28 % → 40 % for 0, 1, 2 and 3+ earlier misses. It is
#    available before the visit and leak-free, but affects only a minority of appointments (history is short).
# 3. **Age matters, and not in a straight line.** Teenagers (26.6 %) and young adults (24.0 %) miss the most;
#    people 65+ the least (15.5 %). Hypertension and diabetes look protective, probably in part because they track older age.
# 4. **The SMS comparison is a trap (Simpson's paradox).** Raw data says SMS recipients miss *more* (27.6 % vs 16.7 %),
#    but SMS goes mostly to far-ahead bookings. Inside every lead-time group SMS recipients miss *less* (3–7 points).
#    Because this is observational data, say "associated with fewer no-shows", never "causes" or "proves it works".
# 5. **Gender, weekday and calendar week add little**, and no trend can be claimed over 6 weeks. Neighbourhood varies
#    (about 15 % to 29 %; it is the clinic location, not the home address) and scholarship patients miss more
#    (23.7 % vs 19.8 %); these should be used with care (see Responsible Use in the report).
#
# **What this means for Task 3:** expect models to find real but limited signal. Use `lead_days`, `prev_no_shows`,
# `age`, `sms_received`, `scholarship`, `neighbourhood`; exclude IDs; judge models with recall, PR-AUC and F1, not accuracy.

# %% [markdown]
# ## 9. Save the list of figures
# All PNG charts are saved in `outputs/figures/`.

# %%
for p in sorted(FIG_DIR.glob("*.png")):
    print(p.name)
