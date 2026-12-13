# Healthcare Appointment No-Show Analysis — Business Report

**Project:** Healthcare Appointment & No-Show Prediction (Digital Egypt Pioneers Initiative)
**Data:** public Kaggle dataset "Medical Appointment No Shows" (Vitória, Brazil, April–June 2016)
**Status:** analysis and prototype. Not validated for real clinical or operational use (see sections 6 and 7).
**Report date:** 23 October 2026 (re-validated 8 December 2026)

---

## 1. Executive summary

**The problem.** About 1 in 5 booked appointments is missed (22,319 of 110,527; **20.2 %**). Every missed slot wastes staff time and delays other patients.

**What we did.** We built a relational SQL database from the raw file, cleaned it (11 impossible rows removed), explored which appointments are missed, compared four prediction models with a simple baseline, checked them for fairness, and built a dashboard.

**What we found.**

1. **Waiting time is the strongest signal.** Appointments booked for the same day are missed **4.6 %** of the time; appointments booked 15 days or more ahead are missed **about 33 %**.
2. **Patients who missed before tend to miss again** (19.2 % with no earlier miss, 39.9 % with three or more).
3. **Teenagers and young adults miss most** (26.6 % and 24.0 %), people 65+ least (15.5 %).
4. **An SMS reminder looks harmful in the raw data, but only because SMS goes mostly to far-ahead bookings.** Compared fairly (same waiting time), patients with an SMS missed *less*, by about 2 to 7 points. This is an association, not proof that SMS works.
5. **Gender, weekday and the calendar week make almost no difference.**

**What the model can do.** The best model (Random Forest) *ranks* appointments by risk moderately well (ROC-AUC 0.744 on 22,102 unseen appointments; 0.500 would be guessing). If staff act only on the **riskiest 20 %** of appointments, that group contains about **39 % of all no-shows**, and about **39 % of the people flagged really do miss** — twice the average, but still 6 in 10 flagged patients would have come anyway.

**What it cannot do.** It cannot say who *will* miss. A simple model that only knows the waiting time already reaches ROC-AUC 0.707, and the four real models are practically tied.

**Our recommendation.**

* Use the score only to **prioritise reminders and friendly confirmation calls**, never to refuse, delay or double-book care.
* Act on the **waiting time** itself (shorter booking horizons, closer reminders): it is the biggest lever and needs no model.
* Run a **small pilot** with a controlled comparison before any roll-out, and fix the **age fairness issue** (section 6) first.
* Start recording **appointment type** and **reasons for cancellation**; the data here has neither.

---

## 2. Data and method

| Step | What was done | Result |
|---|---|---|
| **SQL database** (Task 1) | Raw CSV split into 4 tables (`patients`, `locations`, `appointments`, `patient_conditions`) with integrity rules (e.g. age 0–120, no-show 0/1, every appointment belongs to a real patient). 12 SQL queries. | 110,527 appointments · 62,299 patients · 81 neighbourhoods · period 29 Apr – 8 Jun 2016 |
| **Cleaning** (Task 2) | Removed 5 appointments dated *before* their booking, 1 with age −1 and 5 with age 115. Everything unusual but possible was kept. Fixed spellings (`Hipertension`, `Handcap`), snake_case names, target `no_show` = 1 if the patient did **not** come. | **110,516** clean rows; no-show rate unchanged at 20.2 % |
| **Features** | `lead_days`, weekday, age group, and the patient's earlier appointments/no-shows counted **only from earlier days** (no peeking at the future; checked against a slow brute-force calculation). | No missing values existed; categories one-hot encoded, rare ones merged |
| **Models** (Task 3) | Logistic Regression, Decision Tree, Random Forest, Linear SVM (the fast version of an SVM) and a baseline that only knows the waiting time. `class_weight` for the 80/20 imbalance. Identifiers excluded. | Best model chosen by cross-validation **inside the training data**, not on the test set |
| **Test design** | 80 % train / 20 % test (22,102 appointments), same no-show share in both, and **one patient never appears on both sides**. A second check trains on early weeks and tests on later weeks. | Shuffled-label control gave ROC-AUC 0.498 (no leakage) |

*Note on the "Appointment types" table in the project brief:* the dataset contains **no appointment type**, so that table could not be built. We did not invent one (see section 7).

---

## 3. What drives no-shows

### 3.1 Waiting time between booking and appointment

| Booked ... ahead | Same day | 1–3 days | 4–7 days | 8–14 days | 15–30 days | 31+ days |
|---|---:|---:|---:|---:|---:|---:|
| **No-show rate** | 4.6 % | 22.9 % | 25.2 % | 30.5 % | 32.6 % | 33.0 % |

![No-show rate by lead time](../outputs/figures/03_noshow_by_lead_time.png)

This is the largest effect in the data (Cramér's V = 0.295, "small" on the usual scale but more than twice the next factor, the SMS flag, at 0.127; every other factor is negligible, below 0.10). 34.9 % of appointments are booked for the same day.

### 3.2 Age and history

| Age group | 0–12 | 13–17 | 18–34 | 35–49 | 50–64 | 65+ |
|---|---:|---:|---:|---:|---:|---:|
| **No-show rate** | 20.5 % | 26.6 % | 24.0 % | 20.5 % | 16.7 % | 15.5 % |

| Earlier no-shows of the same patient | 0 | 1 | 2 | 3 or more |
|---|---:|---:|---:|---:|
| **No-show rate** | 19.2 % | 25.0 % | 27.9 % | 39.9 % |

Only 3.3 % of appointments belong to patients with two or more earlier misses, and the data covers only six weeks, so most patients have little history.

### 3.3 The SMS reminder: why the raw numbers mislead

Raw: patients **with** an SMS missed 27.6 %, **without** 16.7 %. But **no SMS is sent for same-day bookings** and about 60 % of appointments booked four or more days ahead get one, and far-ahead bookings are missed most anyway. Comparing like with like:

| Booked ... ahead | 1–3 days | 4–7 days | 8–14 days | 15–30 days | 31+ days |
|---|---:|---:|---:|---:|---:|
| No SMS | 23.0 % | 27.1 % | 33.8 % | 36.9 % | 37.5 % |
| SMS received | 21.3 % | 24.0 % | 28.1 % | 29.8 % | 30.2 % |

![SMS compared within the same lead time](../outputs/figures/05_sms_vs_lead_time.png)

In every group the SMS patients missed *less*. This is a classic reversal (Simpson's paradox). Because this is observational data and we do not know the clinic's rule for sending SMS, the safe statement is: *"among appointments booked the same number of days ahead, those with an SMS were missed less often."* To learn whether reminders **cause** fewer no-shows, run a small randomised trial (section 5).

### 3.4 Other factors

* **Scholarship** (welfare programme): 23.7 % vs 19.8 % without. **Hypertension** 17.3 % and **diabetes** 18.0 % look protective, probably in part because those patients are older; we cannot separate the two with this data.
* **Gender**: 20.0 % (male) vs 20.3 % (female): no practical difference. **Weekday**: 19.3 % (Thursday) to 21.2 % (Friday).
* **Neighbourhood**: from 14.6 % to 28.9 % among the 69 neighbourhoods with at least 200 appointments. This is where the **clinic** is, not where the patient lives, and the dashboard uses bars instead of a map because the data has no coordinates.
* **Time**: the weekly rate stays between 18.1 % and 21.7 %. Six weeks cannot show a long-term trend.

---

## 4. The prediction models

### 4.1 Comparison on the unseen test set (22,102 appointments)

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Share of no-shows inside the riskiest 20 % |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (waiting time only) | 0.707 | 0.313 | 28.9 % | 92.4 % | 0.441 | 33.3 % |
| Logistic Regression | 0.736 | 0.369 | 31.7 % | 78.6 % | 0.452 | 37.7 % |
| Decision Tree | 0.735 | 0.358 | 32.6 % | 73.2 % | 0.451 | 38.8 % |
| **Random Forest** (best by cross-validation) | **0.744** | **0.379** | 31.8 % | 79.9 % | 0.455 | 38.9 % |
| Linear SVM | 0.737 | 0.370 | 31.9 % | 77.6 % | 0.452 | 37.9 % |

Random guessing gives ROC-AUC 0.500 and PR-AUC 0.202 (the no-show rate). Precision, recall and F1 use each model's own best cut-off, which flags about half of all appointments (too many to act on); the last column is the more realistic use.

![ROC and precision-recall curves](../outputs/model/figures/01_roc_pr_curves.png)

**How to read this honestly:**

* **The four real models are practically tied.** Random Forest's 95 % range for PR-AUC (0.367–0.391) overlaps with the others. Logistic Regression is nearly as good and much easier to explain to staff.
* **Most of the signal is waiting time.** All other columns together add only about +0.037 ROC-AUC over the baseline.
* **Accuracy is the wrong yardstick.** At the best cut-off accuracy is 61 %, *below* the 80 % you get by always guessing "will attend".
* **It holds up over time.** Trained on early weeks and tested on later weeks: ROC-AUC 0.730 (Random Forest).

### 4.2 The three risk tiers

Scores were made by models that never saw the appointment they score (5-fold, grouped by patient). Appointments are split into tiers by rank:

| Tier | Share of appointments | Real no-show rate | Suggested use |
|---|---:|---:|---|
| **High** (riskiest 20 %) | 20 % | **38.6 %** | Consider a friendly reminder or confirmation call |
| **Medium** | 30 % | 26.9 % | Standard reminder process |
| **Low** (lowest 50 %) | 50 % | **8.8 %** | No extra action |

![Real no-show rate by risk decile](../outputs/model/figures/04_lift_by_decile.png)

*Illustration (not a forecast):* out of 1,000 appointments, about 202 are missed on average. The tiers would contain roughly 77 (High, 200 appointments), 81 (Medium, 300) and 44 (Low, 500). A call list of the 200 high-risk appointments therefore reaches about 77 of the 202 no-shows, instead of the 40 a random list of 200 would reach. Whether that is worth the calling time depends on costs the data does not contain.

---

## 5. Recommendations

1. **Use tiers, not probabilities.** Show staff "High / Medium / Low", never "73 % chance". The score only ranks; it is not a calibrated probability.
2. **Target reminders, keep care unchanged.** High tier: extra reminder or confirmation call. No change to the patient's care, priority or slot.
3. **Work on waiting time.** Offer shorter booking horizons, same-day slots and a reminder closer to the visit for far-ahead bookings. This needs no model and addresses the largest effect found (association, not proven cause).
4. **Test reminders properly.** Randomly give half of a group of far-ahead bookings an extra reminder and compare. This settles the SMS question the data cannot.
5. **Pilot first.** Start with one clinic, measure no-show rate, calls made and patient complaints against a comparison group, for several weeks before widening.
6. **Collect better data.** Appointment type, specialty, cancellation vs. true no-show, reminder timing and channel, distance to clinic, and a longer time span.
7. **Review the age fairness issue before any use** (section 6.3).

---

## 6. Responsible use

### 6.1 Intended use and limits

| This model **may** be used to ... | This model must **not** be used to ... |
|---|---|
| Rank upcoming appointments so that reminders and confirmation calls can be prioritised | Refuse, delay or de-prioritise anyone's care |
| Plan staffing and reminder workload in aggregate | Automatically overbook, double-book or cancel without a human check |
| Support a *monitored pilot* | Judge, score or blame an individual patient or a neighbourhood |
| | Be used in another hospital, region, country or year without re-checking and re-training on local data |

### 6.2 Human oversight and communication

* A person decides what to do with a flag and can overrule it. Staff should be told the main drivers of the score (waiting time, age, earlier no-shows); the prototype API does **not** yet explain individual scores, so this must be added before real use.
* Wording to patients must be supportive ("we would like to remind you"), not punitive. Never tell a patient that they were "predicted" to miss.
* Staff training should state plainly: **about 6 in 10 flagged patients would have come anyway.**

### 6.3 Fairness findings

We checked the best model by gender, age group and scholarship on the unseen test set, in the realistic scenario where only the riskiest 20 % are flagged:

| Group | Share flagged High | Share of real no-shows caught |
|---|---:|---:|
| Female / Male | 21.3 % / 17.8 % | 40.1 % / 36.9 % |
| Age 0–12 | 22.6 % | 44.5 % |
| Age 13–17 | 46.7 % | 64.8 % |
| Age 18–34 | 44.0 % | 71.1 % |
| Age 35–49 | 16.0 % | 30.6 % |
| Age 50–64 | 0.6 % | 2.1 % |
| Age 65+ | 0.0 % | 0.2 % |
| No scholarship / scholarship | 18.6 % / 33.2 % | 36.1 % / 61.5 % |

![Fairness check](../outputs/model/figures/05_fairness.png)

* **Gender is balanced.** The catch rates differ by about 3 points.
* **Age is not.** With one cut-off for everyone, nearly half of 13–34-year-olds are flagged but **almost nobody over 50**, although about 16 % of older patients (16.3 % of those aged 50–64, 15.6 % of those 65+) also miss their appointments. Some gap is expected (younger patients really do miss more), but this one is large. Consequences: young adults receive most of the extra calls (and most of the false alarms), while older patients who would benefit from a reminder receive none.
* **Scholarship patients are flagged more often.** Scholarship indicates participation in a welfare programme, so it acts as a proxy for low income.
* **Before any use:** (a) decide deliberately whether the cut-off should differ by age group, accepting the trade-off; (b) drop `gender` and `scholarship` from the inputs unless there is a documented reason for them (their contribution to the model is small); (c) report the same fairness table every month.

### 6.4 Privacy and data protection

* The model needs **no identifiers**: patient id, name and phone number are not inputs. The prototype API (`api/`) rejects any such field by design.
* This dataset is public and pseudonymised. A **real** deployment handles personal health data and needs a legal basis, consent or notice where required, access control and a retention rule. Check with your data-protection officer and local law (in Egypt, for example, the Personal Data Protection Law No. 151 of 2020). The authors are not lawyers.
* The prototype code stores no request data (the web server's own access log should still be checked and configured); a production system would also need audit logging that does not expose patient data.

### 6.5 Feedback loops and monitoring

* If staff call high-risk patients and the calls work, the no-show rate in that group falls and the model's *future* training data changes. Compare against a control group so the effect can be measured.
* `prev_no_shows` means a patient's past misses raise the score for their future appointments. Do not let it become a permanent label: review how long old no-shows should count.
* Re-check performance and the fairness table on new data regularly; retrain when accuracy drifts.
* Keep the **model card** (`outputs/model/model_card.json`) with the model: it lists the cut-offs, the honest performance numbers and the intended and forbidden uses. The API repeats the use policy in every answer.

---

## 7. Limitations

**About the data**

* **Only six weeks** (29 April – 8 June 2016), from **one region in Brazil**, now more than ten years old. Nothing here shows seasonal patterns, and the results must **not** be assumed to hold in Egypt or in any other health system.
* **No appointment type** (check-up, specialist, imaging ...) and no clinician, so a table of appointment types could not be created even though the project brief asks for one. The type would probably explain a lot.
* **Neighbourhood is the clinic location**, not the patient's home; there are no coordinates, so no map.
* **Three weekdays have no appointments at all** (23, 26 and 27 May), which makes that week look thin. The reason is unknown.
* **What "no-show" means is not documented**: we cannot tell a forgotten visit from a cancellation or a patient who was seen elsewhere.
* The SMS column is a yes/no flag with no date, number or sending rule. Gender has only two values, and age is stored per appointment.
* **Cleaning removed 11 rows** (0.01 %); the 5 appointments dated before their booking were all no-shows, so removing them is a judgement call (documented in `docs/cleaning_rules.md`). The rate did not change.

**About the analysis**

* Everything in section 3 is an **association**, not a cause. "Waiting time causes no-shows" and "SMS reduces no-shows" are not proven by this data.
* With 110,000 rows almost any difference is "statistically significant"; we therefore reported effect sizes, and only waiting time and the SMS flag reach even a "small" one.

**About the model**

* **Moderate accuracy.** ROC-AUC 0.744 on the random split, 0.730 on the time-ordered check. At the best cut-off, precision is 31.8 % (68 % of flagged patients would have come).
* The four models are statistically tied, so the "best" model was selected on a very small margin.
* The score is a **ranking**, not a probability (class weights distort it). The tier cut-offs were set on this data and would need recalibration elsewhere.
* The age gap in who gets flagged (section 6.3) is **not fixed** in this version.
* The test set is one random 20 % of one dataset from one place; no external validation was possible.

**About the prototype software**

* The stand-alone HTML dashboard was tested in a browser. The **Dash version, the FastAPI service and the MySQL database path were run for real on 8 December 2026** (MariaDB 10.4.32 for the database; Plotly/Dash and uvicorn for the services): all 15 dashboard segments rendered, the API answered, and all 12 SQL results matched the archived reference. The **Docker image was not built**. The README lists exactly what was and was not tested.

---

## 8. Reproducing this work

One command rebuilds everything from the raw file: `python run_pipeline.py` (about 7 minutes). Automatic checks: `python -m unittest discover tests`. The README explains every folder, the dashboard (`dashboard/noshow_dashboard.html`) and the optional API.

## 9. Glossary

* **No-show rate** — missed appointments ÷ all appointments.
* **Lead time (`lead_days`)** — days between booking and the appointment.
* **ROC-AUC** — chance that a randomly chosen no-show gets a higher score than a randomly chosen attendee (0.5 = guessing, 1.0 = perfect).
* **PR-AUC** — like ROC-AUC but focused on the rare class; guessing equals the no-show rate (0.202 here).
* **Precision** — of the appointments flagged, the share that really were missed. **Recall** — of all missed appointments, the share that were flagged.
* **Confidence interval (95 % range)** — the range the true value probably lies in; wide for small groups.
* **Cramér's V** — size of a link between two categories (below 0.10 negligible, 0.10–0.30 small).
* **Data leakage** — accidentally letting a model see information from the future or from the answer, which makes test results look better than real life.
* **Simpson's paradox** — a pattern that reverses once you compare like with like (here: SMS).
