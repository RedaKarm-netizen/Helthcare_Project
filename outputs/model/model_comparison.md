# Model comparison - no-show prediction

*Data:* `data\processed\clean_appointments.csv` - 110,516 appointments, 20.2% no-shows. *Seed:* 42.

## Key takeaways (written automatically from the numbers below)

1. **The models can rank risk, but only moderately.** Best model: **Random Forest** (ROC-AUC 0.744, PR-AUC 0.379; random guessing = 0.500 and 0.202). All four real models land between 0.735 and 0.744 ROC-AUC.
2. **It is practically a tie.** The 95 % interval of Random Forest's PR-AUC overlaps with: Logistic Regression, Decision Tree, Linear SVM. Differences that small can be luck, so if predictions must be *explained* to staff, the simpler Logistic Regression is a reasonable choice.
3. **Most of the signal is lead time.** Knowing only how far ahead the appointment was booked already gives ROC-AUC 0.707; all other columns together add +0.037.
4. **Accuracy is the wrong yardstick.** At its F1-optimal cut-off the Random Forest flags 50.8% of appointments, catching 79.9% of no-shows but with only 31.8% precision (accuracy 61.3%, below the 79.8% you get by always guessing 'will attend'). That is the price of catching most no-shows.
5. **A realistic use:** act only on the riskiest 20 % of appointments. They contain 38.9% of all no-shows, and 39.3% of them really are no-shows (average 20.2%): 1.95x better than picking at random.
6. **A usable ranking at both ends.** The lowest-scoring 30 % of appointments are no-shows only 3.1% of the time; the highest-scoring 10 % are no-shows 42.8% of the time (see the lift chart).
7. **It holds up over time.** Trained on earlier weeks and tested on later weeks, Random Forest gets ROC-AUC 0.730 (vs 0.744 with the random split).
8. **Fairness warning (age):** with one cut-off for everyone, recall differs by 64 points between age groups (18-34 highest, 65+ lowest). In the 'riskiest 20 %' scenario, 44.0% of 18-34 year-olds are flagged but only 0.6% of 50-64 and 0.0% of 65+. Gender is balanced (recall gap 0.3 points). See section 6.

## 1. Set-up (how the exam was run)

* **Test set:** 22,102 appointments (20 %), never used for training, model choice or threshold choice; 20.2% no-shows (same share as the training part = *stratified*).
* **Patient-grouped:** all appointments of one patient are on the same side of the split, so a model cannot score well by recognising returning patients.
* **Inputs (features):** age, lead_days, is_same_day, prev_appointments, prev_no_shows, handicap, scholarship, hypertension, diabetes, alcoholism, sms_received, gender, neighbourhood, appointment_weekday, age_group.
* **Excluded:** `patient_id`, `appointment_id` (identifiers), raw dates (replaced by `lead_days`, weekday), `has_handicap` (duplicate of `handicap`).
* **Imbalance:** `class_weight='balanced'` in every model (missing a no-show costs ~4x more than a false alarm during training).
* **Selection rule:** best model = highest **cross-validated PR-AUC inside the training data**. The yes/no cut-off (threshold) of each model is the one that maximises F1 inside the training data. Neither used the test set.
* **Baseline:** a logistic regression that only knows `lead_days` - the simplest sensible idea. A complex model must beat it to deserve its complexity.

## 2. Results on the test set

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1 | Accuracy | Caught in riskiest 20 % | CV PR-AUC (train) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline (lead time only) | 0.707 | 0.313 | 28.9% | 92.4% | 0.441 | 52.6% | 33.3% (lift 1.67x) | 0.305 |
| Logistic Regression | 0.736 | 0.369 | 31.7% | 78.6% | 0.452 | 61.5% | 37.7% (lift 1.88x) | 0.358 |
| Decision Tree | 0.735 | 0.358 | 32.6% | 73.2% | 0.451 | 64.0% | 38.8% (lift 1.94x) | 0.349 |
| Random Forest **(best)** | 0.744 | 0.379 | 31.8% | 79.9% | 0.455 | 61.3% | 38.9% (lift 1.95x) | 0.362 |
| Linear SVM | 0.737 | 0.370 | 31.9% | 77.6% | 0.452 | 62.0% | 37.9% (lift 1.90x) | 0.358 |

Random guessing would give ROC-AUC 0.500 and PR-AUC 0.202 (= the no-show rate). *Caught in riskiest 20 %* = if staff only act on the 20 % highest-risk appointments, this share of all no-shows is among them.

**95 % confidence intervals** (bootstrap: the test set is re-drawn 200 times; if two models' ranges overlap, the difference may be luck):

* Baseline (lead time only): ROC-AUC 0.707 (0.701-0.715), PR-AUC 0.313 (0.304-0.323), F1 0.441 (0.433-0.449)
* Logistic Regression: ROC-AUC 0.736 (0.730-0.744), PR-AUC 0.369 (0.357-0.384), F1 0.452 (0.443-0.461)
* Decision Tree: ROC-AUC 0.735 (0.728-0.742), PR-AUC 0.358 (0.346-0.368), F1 0.451 (0.442-0.460)
* Random Forest: ROC-AUC 0.744 (0.737-0.752), PR-AUC 0.379 (0.367-0.391), F1 0.455 (0.446-0.464)
* Linear SVM: ROC-AUC 0.737 (0.730-0.744), PR-AUC 0.370 (0.358-0.384), F1 0.452 (0.442-0.460)

## 3. Confusion matrices (test set)

Rows = what really happened, columns = what the model predicted (positive = no-show).

| Model | True neg. (came, predicted come) | False pos. (came, flagged) | False neg. (no-show missed) | True pos. (no-show caught) |
|---|---:|---:|---:|---:|
| Baseline (lead time only) | 7,510 | 10,130 | 340 | 4,122 |
| Logistic Regression | 10,092 | 7,548 | 955 | 3,507 |
| Decision Tree | 10,880 | 6,760 | 1,196 | 3,266 |
| Random Forest | 9,979 | 7,661 | 896 | 3,566 |
| Linear SVM | 10,242 | 7,398 | 1,001 | 3,461 |

![ROC and PR curves](figures/01_roc_pr_curves.png)

![Confusion matrix](figures/02_confusion_matrix_best.png)

## 4. Robustness: train on the past, test on the future

Trained on appointments up to 2016-05-30 (79,788 rows), tested on the later ones (30,728 rows, 18.4% no-shows). This is closer to real use, where the model predicts tomorrow from yesterday.

| Model | ROC-AUC | PR-AUC |
|---|---:|---:|
| Baseline (lead time only) | 0.686 | 0.275 |
| Logistic Regression | 0.727 | 0.337 |
| Decision Tree | 0.721 | 0.311 |
| Random Forest | 0.730 | 0.332 |
| Linear SVM | 0.727 | 0.337 |

## 5. What the best model relies on

Permutation importance of **Random Forest** (how much PR-AUC drops when one column is shuffled):

| Column | Importance |
|---|---:|
| lead_days | 0.0693 |
| is_same_day | 0.0336 |
| age | 0.0241 |
| prev_no_shows | 0.0197 |
| age_group | 0.0181 |
| neighbourhood | 0.0094 |
| sms_received | 0.0082 |
| gender | 0.0038 |

*Reading note:* `age` and `age_group` carry the same information, and so do `lead_days` and `is_same_day`. When one is shuffled the model leans on its twin, so each bar *understates* the true importance of the underlying idea (age; booking lead time).

![Importance](figures/03_feature_importance.png)

![Lift](figures/04_lift_by_decile.png)

## 6. Fairness check (best model, test set)

We compare how the model treats groups. **Recall** = share of real no-shows the model catches; **false-alarm rate** = share of patients who would have come but were flagged anyway (a false alarm costs the patient, e.g. an unnecessary call or a double-booked slot). Groups have different real no-show rates, so equal 'flagged share' is *not* expected; what matters is whether error rates differ. Rule of thumb used here: a gap above 5 points with non-overlapping 95 % intervals deserves attention. Groups with fewer than 20 no-shows or 20 attendees are marked 'too few'.

**6a. At the model's own cut-off** (the F1-optimal threshold; flags a large share of appointments)

| Attribute | Group | n | Real no-show rate | Flagged | Recall | False-alarm rate | ROC-AUC inside group | Enough data |
|---|---|---:|---:|---:|---:|---:|---:|:---:|
| gender | F | 14,064 | 20.4% | 52.1% | 79.8% | 44.9% | 0.737 | yes |
| gender | M | 8,038 | 19.8% | 48.6% | 80.1% | 40.8% | 0.756 | yes |
| age group | 0-12 | 4,231 | 20.7% | 58.9% | 91.9% | 50.3% | 0.757 | yes |
| age group | 13-17 | 1,257 | 27.6% | 64.4% | 86.2% | 56.2% | 0.678 | yes |
| age group | 18-34 | 4,890 | 24.0% | 63.6% | 94.6% | 53.8% | 0.749 | yes |
| age group | 35-49 | 4,379 | 20.3% | 64.2% | 93.1% | 56.8% | 0.738 | yes |
| age group | 50-64 | 4,399 | 16.3% | 33.9% | 53.5% | 30.1% | 0.703 | yes |
| age group | 65+ | 2,946 | 15.6% | 17.3% | 30.6% | 14.8% | 0.703 | yes |
| scholarship | 0 | 19,977 | 19.9% | 49.8% | 78.4% | 42.7% | 0.740 | yes |
| scholarship | 1 | 2,125 | 23.3% | 60.5% | 91.7% | 51.0% | 0.768 | yes |

![Fairness](figures/05_fairness.png)

* **gender:** recall gap 0.3 points (M highest, F lowest; intervals clearly apart: no); false-alarm gap 4.1 points (F highest, M lowest; clearly apart: yes).
* **age group:** recall gap 64.0 points (18-34 highest, 65+ lowest; intervals clearly apart: yes); false-alarm gap 42.0 points (35-49 highest, 65+ lowest; clearly apart: yes).
* **scholarship:** recall gap 13.3 points (1 highest, 0 lowest; intervals clearly apart: yes); false-alarm gap 8.4 points (1 highest, 0 lowest; clearly apart: yes).

**6b. Only the riskiest 20 % of appointments are flagged** (score cut-off 0.636; closer to how a clinic would really use the scores)

| Attribute | Group | Flagged | Recall | False-alarm rate |
|---|---|---:|---:|---:|
| gender | F | 21.3% | 40.1% | 16.4% |
| gender | M | 17.8% | 36.9% | 13.1% |
| age group | 0-12 | 22.6% | 44.5% | 16.9% |
| age group | 13-17 | 46.7% | 64.8% | 39.8% |
| age group | 18-34 | 44.0% | 71.1% | 35.4% |
| age group | 35-49 | 16.0% | 30.6% | 12.3% |
| age group | 50-64 | 0.6% | 2.1% | 0.3% |
| age group | 65+ | 0.0% | 0.2% | 0.0% |
| scholarship | 0 | 18.6% | 36.1% | 14.3% |
| scholarship | 1 | 33.2% | 61.5% | 24.6% |

* **gender:** recall gap 3.2 points (F highest, M lowest); false-alarm gap 3.3 points (F highest, M lowest).
* **age group:** recall gap 70.9 points (18-34 highest, 65+ lowest); false-alarm gap 39.8 points (13-17 highest, 65+ lowest).
* **scholarship:** recall gap 25.4 points (1 highest, 0 lowest); false-alarm gap 10.4 points (1 highest, 0 lowest).

**Why the age gap exists:** real no-show rates differ by age (teenagers and young adults miss more, people 65+ miss less), so the model gives younger patients higher scores, and a single cut-off for everyone then flags them far more often. Some difference is therefore expected. But the size of the gap means the same score cut-off does *not* treat age groups equally: for example, if flagged patients were double-booked, young adults would carry most of the cost of false alarms. The model must never be used to deny or delay care. See the Responsible Use section of the report.

## 7. Reproduce

```
python scripts/train_models.py --data data\processed\clean_appointments.csv --out <folder>
```
