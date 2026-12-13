> **WARNING - REHEARSAL RUN.** This report was produced from a tiny file. With only a handful of no-shows in the test set,
> every number below is dominated by luck. It proves that the code works, **not** that any model is good.

# Model comparison - no-show prediction

*Data:* `data\processed\sample_200.csv` - 200 appointments, 20.0% no-shows. *Seed:* 42.

## Key takeaways (written automatically from the numbers below)

1. **The models can rank risk, but only moderately.** Best model: **Random Forest** (ROC-AUC 0.617, PR-AUC 0.310; random guessing = 0.500 and 0.200). All four real models land between 0.617 and 0.781 ROC-AUC.
2. **Random Forest is clearly ahead** of the other models (its PR-AUC interval does not overlap with theirs).
3. **Most of the signal is lead time.** Knowing only how far ahead the appointment was booked already gives ROC-AUC 0.543; all other columns together add +0.074.
4. **Accuracy is the wrong yardstick.** At its F1-optimal cut-off the Random Forest flags 55.0% of appointments, catching 75.0% of no-shows but with only 27.3% precision (accuracy 55.0%, below the 80.0% you get by always guessing 'will attend'). That is the price of catching most no-shows.
5. **A realistic use:** act only on the riskiest 20 % of appointments. They contain 37.5% of all no-shows, and 37.5% of them really are no-shows (average 20.0%): 1.88x better than picking at random.
6. **A usable ranking at both ends.** The lowest-scoring 30 % of appointments are no-shows only 8.3% of the time; the highest-scoring 10 % are no-shows 50.0% of the time (see the lift chart).

## 1. Set-up (how the exam was run)

* **Test set:** 40 appointments (20 %), never used for training, model choice or threshold choice; 20.0% no-shows (same share as the training part = *stratified*).
* **Patient-grouped:** all appointments of one patient are on the same side of the split, so a model cannot score well by recognising returning patients.
* **Inputs (features):** age, lead_days, is_same_day, prev_appointments, prev_no_shows, handicap, scholarship, hypertension, diabetes, alcoholism, sms_received, gender, neighbourhood, appointment_weekday, age_group.
* **Excluded:** `patient_id`, `appointment_id` (identifiers), raw dates (replaced by `lead_days`, weekday), `has_handicap` (duplicate of `handicap`).
* **Imbalance:** `class_weight='balanced'` in every model (missing a no-show costs ~4x more than a false alarm during training).
* **Selection rule:** best model = highest **cross-validated PR-AUC inside the training data**. The yes/no cut-off (threshold) of each model is the one that maximises F1 inside the training data. Neither used the test set.
* **Baseline:** a logistic regression that only knows `lead_days` - the simplest sensible idea. A complex model must beat it to deserve its complexity.

## 2. Results on the test set

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Accuracy | Caught in riskiest 20 % | CV PR-AUC (train) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline (lead time only) | 0.543 | 0.224 | 25.0% | 50.0% | 0.333 | 60.0% | 12.5% (lift 0.62x) | 0.439 |
| Logistic Regression | 0.750 | 0.375 | 33.3% | 87.5% | 0.483 | 62.5% | 50.0% (lift 2.50x) | 0.412 |
| Decision Tree | 0.713 | 0.444 | 38.5% | 62.5% | 0.476 | 72.5% | 50.0% (lift 2.50x) | 0.281 |
| Random Forest **(best)** | 0.617 | 0.310 | 27.3% | 75.0% | 0.400 | 55.0% | 37.5% (lift 1.88x) | 0.436 |
| Linear SVM | 0.781 | 0.410 | 33.3% | 87.5% | 0.483 | 62.5% | 50.0% (lift 2.50x) | 0.392 |

Random guessing would give ROC-AUC 0.500 and PR-AUC 0.200 (= the no-show rate). *Caught in riskiest 20 %* = if staff only act on the 20 % highest-risk appointments, this share of all no-shows is among them.

## 3. Confusion matrices (test set)

Rows = what really happened, columns = what the model predicted (positive = no-show).

| Model | True neg. (came, predicted come) | False pos. (came, flagged) | False neg. (no-show missed) | True pos. (no-show caught) |
|---|---:|---:|---:|---:|
| Baseline (lead time only) | 20 | 12 | 4 | 4 |
| Logistic Regression | 18 | 14 | 1 | 7 |
| Decision Tree | 24 | 8 | 3 | 5 |
| Random Forest | 16 | 16 | 2 | 6 |
| Linear SVM | 18 | 14 | 1 | 7 |

![ROC and PR curves](figures/01_roc_pr_curves.png)

![Confusion matrix](figures/02_confusion_matrix_best.png)

## 5. What the best model relies on

Permutation importance of **Random Forest** (how much PR-AUC drops when one column is shuffled):

| Column | Importance |
|---|---:|
| is_same_day | 0.0510 |
| age | 0.0384 |
| lead_days | 0.0354 |
| age_group | 0.0350 |
| prev_appointments | 0.0153 |
| scholarship | 0.0063 |
| handicap | 0.0054 |
| alcoholism | 0.0000 |

*Reading note:* `age` and `age_group` carry the same information, and so do `lead_days` and `is_same_day`. When one is shuffled the model leans on its twin, so each bar *understates* the true importance of the underlying idea (age; booking lead time).

![Importance](figures/03_feature_importance.png)

![Lift](figures/04_lift_by_decile.png)

## 6. Fairness check (best model, test set)

We compare how the model treats groups. **Recall** = share of real no-shows the model catches; **false-alarm rate** = share of patients who would have come but were flagged anyway (a false alarm costs the patient, e.g. an unnecessary call or a double-booked slot). Groups have different real no-show rates, so equal 'flagged share' is *not* expected; what matters is whether error rates differ. Rule of thumb used here: a gap above 5 points with non-overlapping 95 % intervals deserves attention. Groups with fewer than 20 no-shows or 20 attendees are marked 'too few'.

**6a. At the model's own cut-off** (the F1-optimal threshold; flags a large share of appointments)

| Attribute | Group | n | Real no-show rate | Flagged | Recall | False-alarm rate | ROC-AUC inside group | Enough data |
|---|---|---:|---:|---:|---:|---:|---:|:---:|
| gender | F | 24 | 16.7% | 66.7% | 100.0% | 60.0% | 0.650 | too few |
| gender | M | 16 | 25.0% | 37.5% | 50.0% | 33.3% | 0.646 | too few |
| age group | 0-12 | 8 | 0.0% | 25.0% | n/a | 25.0% | nan | too few |
| age group | 13-17 | 4 | 75.0% | 50.0% | 33.3% | 100.0% | 0.000 | too few |
| age group | 18-34 | 6 | 50.0% | 83.3% | 100.0% | 66.7% | 0.778 | too few |
| age group | 35-49 | 8 | 25.0% | 75.0% | 100.0% | 66.7% | 0.500 | too few |
| age group | 50-64 | 8 | 0.0% | 37.5% | n/a | 37.5% | nan | too few |
| age group | 65+ | 6 | 0.0% | 66.7% | n/a | 66.7% | nan | too few |
| scholarship | 0 | 33 | 12.1% | 51.5% | 75.0% | 48.3% | 0.629 | too few |
| scholarship | 1 | 7 | 57.1% | 71.4% | 75.0% | 66.7% | 0.500 | too few |

![Fairness](figures/05_fairness.png)

* **gender:** too few rows per group to compare.
* **age group:** too few rows per group to compare.
* **scholarship:** too few rows per group to compare.

**6b. Only the riskiest 20 % of appointments are flagged** (score cut-off 0.565; closer to how a clinic would really use the scores)

| Attribute | Group | Flagged | Recall | False-alarm rate |
|---|---|---:|---:|---:|
| gender | F | 25.0% | 50.0% | 20.0% | *(too few)*
| gender | M | 12.5% | 25.0% | 8.3% | *(too few)*
| age group | 0-12 | 0.0% | n/a | 0.0% | *(too few)*
| age group | 13-17 | 0.0% | 0.0% | 0.0% | *(too few)*
| age group | 18-34 | 33.3% | 66.7% | 0.0% | *(too few)*
| age group | 35-49 | 50.0% | 50.0% | 50.0% | *(too few)*
| age group | 50-64 | 0.0% | n/a | 0.0% | *(too few)*
| age group | 65+ | 33.3% | n/a | 33.3% | *(too few)*
| scholarship | 0 | 21.2% | 50.0% | 17.2% | *(too few)*
| scholarship | 1 | 14.3% | 25.0% | 0.0% | *(too few)*


**Why the age gap exists:** real no-show rates differ by age (teenagers and young adults miss more, people 65+ miss less), so the model gives younger patients higher scores, and a single cut-off for everyone then flags them far more often. Some difference is therefore expected. But the size of the gap means the same score cut-off does *not* treat age groups equally: for example, if flagged patients were double-booked, young adults would carry most of the cost of false alarms. The model must never be used to deny or delay care. See the Responsible Use section of the report.

## 7. Reproduce

```
python scripts/train_models.py --data data\processed\sample_200.csv --out <folder>
```
