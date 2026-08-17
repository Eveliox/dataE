# Machine Learning Study Guide

Everything about the machine-learning half of this project — from "what supervised learning actually is" to a trained, evaluated, saved model. Read straight through, or scroll to the section you need.

---

## Table of Contents

0. [The ML mindset](#0-the-ml-mindset)
1. [What supervised learning IS](#1-what-supervised-learning-is)
2. [The complete ML workflow](#2-the-complete-ml-workflow)
3. [Time-aware ML: windows and cutoffs](#3-time-aware-ml-windows-and-cutoffs)
4. [The leakage problem in depth](#4-the-leakage-problem-in-depth)
5. [Feature engineering](#5-feature-engineering)
6. [Data preparation: missing values & scaling](#6-data-preparation-missing-values--scaling)
7. [Class imbalance](#7-class-imbalance)
8. [Train/test split done right](#8-traintest-split-done-right)
9. [The two models we used](#9-the-two-models-we-used)
10. [Evaluation metrics done honestly](#10-evaluation-metrics-done-honestly)
11. [Interpretation](#11-interpretation)
12. [scikit-learn engineering: Pipelines](#12-scikit-learn-engineering-pipelines)
13. [Common ML traps](#13-common-ml-traps)
14. [Cheat sheets](#14-cheat-sheets)

---

# 0. The ML mindset

Machine learning is not magic. It's **fitting a function to data**. The model is only ever as good as:

1. **The data** you gave it
2. **The features** you engineered
3. **The evaluation** you used to measure honesty

Three principles that carry through everything:

### Principle 1 — Your evaluation is the model's ceiling

A model that reports 95% accuracy is worthless if the accuracy is measured incorrectly. Getting evaluation right is *harder* than picking the algorithm.

### Principle 2 — Leakage is the #1 killer

Most "amazing" first ML results are leaked. If your model looks too good to be true, it almost certainly is. Section 4 goes deep on this.

### Principle 3 — Simple beats fancy, usually

Logistic regression beats neural networks for tabular data more often than the internet admits. Start with the simplest model that could work; only add complexity when metrics prove you need it.

---

# 1. What supervised learning IS

**Supervised learning = learn a function from examples.**

You give the algorithm:
- **Inputs (X)** — rows of feature values
- **Correct outputs (y)** — the label for each row

The algorithm searches for a function `f(X) ≈ y` — some rule that maps features to the label. Once trained, that function predicts labels for new rows it's never seen.

## Our concrete example

```
Input row (X):  [recency_days=233, frequency=12, monetary_total=77556, ...]
Target (y):     is_churned = 1
```

We have 4,811 examples like this. The model asks:
> "What combination of feature values reliably predicts `is_churned = 1`?"

It might learn implicit rules like:
> "If recency > 300 AND frequency < 3 → churn probability ~90%"
> "If frequency > 20 AND monetary > 5000 → churn probability ~10%"

Different algorithms find these rules in different ways. Some are human-readable (decision trees), some are opaque (random forests, neural nets). The setup is always the same: **learn f(X) ≈ y from labeled examples.**

## Two flavors of supervised learning

| Type | Target y | Example |
|---|---|---|
| **Classification** | Discrete label | Churn (yes/no), spam, image class |
| **Regression** | Continuous number | Price, temperature, sales |

Ours is **binary classification** — `is_churned` is 0 or 1.

Other classification variants:
- **Multi-class** — 3+ mutually exclusive labels (e.g., "positive/neutral/negative sentiment")
- **Multi-label** — a row can belong to multiple labels at once (e.g., movie genres)

## Related paradigms (for context)

- **Unsupervised learning** — no labels; find structure in data (clustering, dimensionality reduction)
- **Semi-supervised** — some labeled, some not
- **Self-supervised** — invent your own labels from the data (how LLMs are trained)
- **Reinforcement learning** — learn from reward signals over time

Almost all business ML is supervised.

## The Golden Rule

> **A model can only learn what's in the training data.**

If churn during peak Christmas is different from churn during February, and you only trained on Sep-Dec data, the model will be wrong in February. Every prediction is a bet that the future looks like the past you trained on.

Corollary: **the model doesn't understand meaning.** It doesn't know `recency_days` is a duration. To the model, it's just a number. That's why feature engineering matters — good features encode meaning in numbers.

---

# 2. The complete ML workflow

Every supervised ML project follows the same eight steps. Master this once and you can apply it anywhere.

```
┌─────────────────────────────────────────────────────────────┐
│  1. Frame the problem                                       │
│     What are we predicting? What's a "row"? What's success? │
├─────────────────────────────────────────────────────────────┤
│  2. Get the data                                            │
│     ETL — the entire data engineering half of this project  │
├─────────────────────────────────────────────────────────────┤
│  3. Define the label                                        │
│     For us: what "churn" means, precisely                   │
├─────────────────────────────────────────────────────────────┤
│  4. Engineer features                                       │
│     RFM + derived features from the observation window      │
├─────────────────────────────────────────────────────────────┤
│  5.                                │
│     Stratified 80/20 with a pinned random_state             │
├─────────────────────────────────────────────────────────────┤
│  6. Train models                                            │
│     Baseline (LR) → stronger (RF) via Pipelines             │
├─────────────────────────────────────────────────────────────┤
│  7. Evaluate honestly                                       │
│     Precision, recall, F1, ROC-AUC, confusion matrix        │
├─────────────────────────────────────────────────────────────┤
│  8. Interpret + iterate                                     │
│     Feature importance, error analysis, next experiments    │
└─────────────────────────────────────────────────────────────┘
```

## Common process mistakes

- **Skipping step 1.** Spending days building features without a clear success metric. "We want a churn model" is *not* a problem statement. "Reduce churn by 5% by targeting the top 10% at-risk customers with a retention email" is.
- **Merging step 5 into other steps.** Splitting *after* preprocessing → subtle leakage. Always split first.
- **Rushing step 7.** Reporting accuracy without checking class balance, precision, or recall.
- **Skipping step 8.** A model you can't explain is a model you can't trust or improve.

---

# 3. Time-aware ML: windows and cutoffs

**This is the single biggest idea in ML for anything time-related. Get it wrong and every metric lies to you.**

## The problem

Real business predictions happen in real time. At prediction time, you know a customer's history *up to today* — you don't know what they'll do next week. But your training data has all of history laid out. If you build features without pretending "today = some past cutoff," you'll leak future information into the past.

## The setup

Split time into two windows around a **cutoff date**:

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│    OBSERVATION WINDOW      │      PREDICTION WINDOW         │
│    (build features here)   │      (measure label here)      │
│                            │                                │
│    Dec 2009 ────────► Sep 9, 2011 ──────► Dec 9, 2011       │
│                       ↑                                     │
│                    CUTOFF                                   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

- **Observation window** — everything the model gets to see. All features computed from transactions here only.
- **Cutoff date** — the pretend "present." The model is asked: "given what you know up to now, will they churn in the next N days?"
- **Prediction window** — where we look to see if churn actually happened. Gives us the label.

## The label rule (our specific case)

For each customer, look inside the prediction window:
- **Any purchase during those 90 days?** → `is_churned = 0` (not churned)
- **No purchase during those 90 days?** → `is_churned = 1` (churned)

## Why this matters

At prediction time in the real world, the model receives a customer's history up to today. It has never seen "tomorrow." So during training we must simulate this: pick a cutoff, hide everything after it, ask the model to predict what happens next.

Skip this and your model looks incredible in training and fails in production. That's leakage — Section 4.

## Choosing the windows

- **Prediction window length** = your business decision. 90 days is standard for e-commerce; 30 for high-frequency; 180+ for infrequent purchases.
- **Cutoff date** = far enough back that the prediction window fits in your data. If your data ends Dec 9 2011 and prediction window is 90 days, cutoff can be at most Sep 10 2011.
- **Multiple cutoffs (advanced)** = to get more training data, pick 3+ cutoffs (Jan, April, July) and create labeled examples from each. This is called **temporal cross-validation** and is the professional way to handle this.

## What you lose

The prediction window is thrown away for features. Of our 2-year dataset:
- ~21 months → observation → features
- ~3 months → prediction → labels

Larger prediction windows → more data thrown away.

## Time-related feature gotchas

- **Feature `days_since_last_purchase`** — must use cutoff, not "today"
- **Feature `total_lifetime_spend`** — includes only pre-cutoff transactions
- **Feature `avg_days_between_orders`** — computed from pre-cutoff invoices only

Every feature that mentions time must respect the cutoff.

---

# 4. The leakage problem in depth

**Leakage = accidentally letting future information into your features.** The #1 way ML projects silently fail.

## Categories of leakage

### Category 1 — Temporal leakage (what we care about here)

Using data from after the cutoff to build features.

```sql
-- WRONG — no cutoff filter
SELECT customer_id, MAX(invoice_date) FROM transactions GROUP BY customer_id;

-- RIGHT
SELECT customer_id, MAX(invoice_date) FROM transactions
WHERE invoice_date <= '2011-09-09' GROUP BY customer_id;
```

### Category 2 — Preprocessing leakage

Fitting a scaler, imputer, or encoder on the full dataset (train + test) instead of train only.

```python
# WRONG
scaler = StandardScaler().fit(X)          # sees test data
X_train_scaled = scaler.transform(X_train)
X_test_scaled = scaler.transform(X_test)

# RIGHT
scaler = StandardScaler().fit(X_train)    # only train data
X_train_scaled = scaler.transform(X_train)
X_test_scaled = scaler.transform(X_test)
```

Small effect for standardization, huge for target encoding or supervised imputation.

### Category 3 — Duplicate leakage

The same underlying entity appears in both train and test (e.g., you split by row when you should split by customer). Model memorizes the customer, not the pattern.

### Category 4 — Target leakage in features

A feature that is essentially the answer. Classic example: predicting churn using `days_since_last_activity_including_after_cutoff`. Or predicting fraud using a "flagged by fraud team" column that only exists because a fraud analyst reviewed the case *after* the decision.

## Warning signs

- **Suspiciously high accuracy** — 95%+ on your first try? Suspect leakage.
- **One feature has abnormally high importance** — could be the answer in disguise.
- **Big gap between training and test performance in the wrong direction** — test suddenly *better* than train is weird (though small gaps are normal noise).
- **Impossibly good ranking** — model always ranks true positives first, always. Real-world models are noisier.

## The prevention checklist

1. **Split train and test first.** Never let the test set influence anything except final evaluation.
2. **Filter features by cutoff.** Every SQL query building features must include `WHERE date <= cutoff`.
3. **Fit preprocessing on train only.** Use `Pipeline` — it enforces this by design.
4. **Use disjoint time windows for features and labels.** Ours: `<= cutoff` for features, `> cutoff` for labels. No overlap.
5. **Think adversarially** about each feature. "Could this feature only exist because we already know the answer?"

## Our project's specific protections

```python
# Features query
"WHERE invoice_date <= :cutoff_date AND country = :country"

# Labels query
"WHERE invoice_date > :cutoff_date AND invoice_date <= :prediction_end"
```

`<=` on one side, `>` on the other. Zero overlap. Every transaction row belongs to exactly one window, never both.

---

# 5. Feature engineering

**Feature engineering is where domain knowledge meets ML.** Better features often beat better models — a random forest on great features usually beats a deep neural net on raw data.

## What makes a good feature?

- **Signal** — actually correlates with the label
- **Available at prediction time** — not leaked from the future
- **Numeric or easily numeric** — most models require numbers (encoders for categorical)
- **Reasonably scaled** — not extreme outliers that dominate loss functions
- **Interpretable** — you can explain what it means (matters for stakeholders + debugging)

## Feature families for behavioral ML

Almost any customer / user behavior model uses features from these families:

### Recency features
"How long since X happened?"
- Days since last purchase, last login, last support ticket

### Frequency features
"How often does X happen?"
- Purchases per month, sessions per week, tickets per quarter

### Monetary features
"How much of X?"
- Lifetime spend, average basket, total items

### Tenure features
"How long has this entity existed?"
- Days since signup, days between first and last activity

### Behavioral composition
"What kind of X do they do?"
- Product category mix, weekend vs weekday ratio, mobile vs desktop share

### Trend / momentum
"Is X changing?"
- Purchases in last 30 days vs prior 30, spend growth month-over-month

### Interaction
"Do they interact with Y?"
- Number of distinct products, unique support agents, referred friends

## Our 12 features, mapped to families

| Feature | Family |
|---|---|
| recency_days | Recency |
| frequency | Frequency |
| monetary_total, monetary_avg_per_invoice | Monetary |
| tenure_days, days_since_first_purchase | Tenure |
| avg_basket_size, unique_products | Behavioral composition |
| weekend_order_ratio | Behavioral composition |
| avg_days_between_orders | Frequency (derivative) |
| is_single_purchase | Interaction (special-case flag) |

Missing (features we could add):
- **Trend features** — "purchases in last 30 days vs prior 30" would be excellent
- **Product-mix features** — categories bought, price tier
- **Seasonality features** — customer's month-of-first-purchase, months of activity

## SQL vs Python for features

| SQL is best for | Python is best for |
|---|---|
| Heavy `GROUP BY` aggregations | Windowed operations (`shift`, `rolling`) |
| Filtering large tables before compute | Complex per-row logic |
| Anything a warehouse can do faster than pandas | Fetch-once, compute-many patterns |

Our approach:
- SQL: recency, frequency, monetary, tenure, basket, product counts (all `GROUP BY`)
- Python: weekend ratio, avg gap between orders (need per-customer sorted windows, easier in pandas)
- Python: `is_single_purchase` flag (trivial derivation)
- SQL: the label (query the prediction window for who bought)

## RFM — the industry standard framework

**R**ecency, **F**requency, **M**onetary. Developed in the 1990s for direct-mail marketing, still the strongest predictor of customer behavior 30 years later.

- **R**: days since last purchase → higher = more likely to churn
- **F**: number of distinct purchase occasions → higher = stickier
- **M**: total spend → higher = more valuable, often stickier

Our results confirmed the literature: **recency_days was the #1 feature** in both models.

## Feature engineering iterations

Real ML is a loop:

1. Build initial features
2. Train model, evaluate
3. Look at feature importance (the strongest and the weakest)
4. Look at where the model is wrong (which customers, which types)
5. Design new features to capture those cases
6. Repeat

Our next iteration would add trend features (e.g., "purchases in last 30 days") — recency captures "how long since," but trend captures "is momentum slowing" which is often even earlier warning.

---

# 6. Data preparation: missing values & scaling

Two mundane-sounding steps that ML models absolutely require.

## Missing values

Most ML models cannot handle NaN. They crash, or silently do the wrong thing. You must decide:

| Strategy | Pros | Cons |
|---|---|---|
| **Drop the feature** | Simplest | Loses signal from rows that DO have it |
| **Drop the rows** | Simple | Loses data — bad if lots of rows have missing values |
| **Impute with mean/median** | Keeps everyone | Fabricates data; may confuse the model |
| **Impute with sentinel + flag** | Model can learn "missing" as a category | More features to reason about |
| **Model-based imputation** | Sophisticated | Complex; potential leakage |

**Our choice for `avg_days_between_orders`:**
- Impute with median (via `SimpleImputer(strategy="median")`)
- Rely on the existing `is_single_purchase` flag so the model knows which values are imputed

The flag pattern is especially powerful: it converts "missing" into an explicit signal. The model learns "when the flag is on, ignore this feature's actual value."

## Feature scaling

Look at feature ranges from our project:

- `recency_days`: 0 to 646
- `frequency`: 1 to 258
- `monetary_total`: 2.90 to 456,780
- `weekend_order_ratio`: 0.0 to 1.0

**They live on wildly different scales.**

For some models (LR, KNN, SVM, neural nets) this matters *a lot*. The algorithm minimizes error by nudging weights on each feature — but with features on different scales, the "big number" features (monetary_total) dominate and small ones (weekend_ratio) never get a say.

## Standardization

Transform each feature to mean 0, std 1:

```
z = (x - mean) / std
```

After standardization:
- `recency_days` values become "how many standard deviations above/below the average"
- Same for every column
- Model treats them fairly

## When you need scaling

- ✅ Logistic regression
- ✅ SVM, KNN, neural networks
- ✅ K-Means clustering
- ✅ PCA
- ❌ Random forest, gradient boosting (tree splits are scale-invariant)
- ❌ Naive Bayes

## Fit on train only — the critical detail

```python
# WRONG
scaler.fit(X_full_dataset)              # sees test data
X_train_scaled = scaler.transform(X_train)
X_test_scaled = scaler.transform(X_test)

# RIGHT
scaler.fit(X_train)                     # only train
X_train_scaled = scaler.transform(X_train)
X_test_scaled = scaler.transform(X_test)  # test scaled with train's stats
```

The scaler learns mean and std from training data only. Test rows get scaled by those *training* statistics. This prevents leakage.

`Pipeline` (Section 12) enforces this automatically — you never touch the scaler directly.

## Alternatives to standardization

| Method | What it does | When to use |
|---|---|---|
| `StandardScaler` | Mean 0, std 1 | Default; works with most models |
| `MinMaxScaler` | Range [0, 1] | Neural nets, bounded outputs |
| `RobustScaler` | Uses median + IQR | When you have big outliers |
| `PowerTransformer` | Makes distribution Gaussian | When features are very skewed |

For our project, `StandardScaler` was fine.

---

# 7. Class imbalance

Our labels are 57% churned, 43% not-churned. That's **moderately imbalanced**.

## Why this changes everything

A model that ignores every feature and just predicts "churned" for everyone gets 57% accuracy. Beats every under-thought baseline. Zero intelligence.

**Class imbalance is why raw accuracy is a bad metric.** You need precision, recall, ROC-AUC to see what's really happening.

## Two fixes for training

### Fix 1: class weights

Tell the algorithm to penalize errors on the minority class more heavily.

```python
LogisticRegression(class_weight='balanced')
RandomForestClassifier(class_weight='balanced')
```

`'balanced'` automatically weights each class by `n_samples / (n_classes * n_class_i)`. Practical effect: the model tries harder to correctly classify the smaller class.

### Fix 2: resampling

Duplicate minority rows (oversample) or drop majority rows (undersample) so the training set is 50/50.

- **Random oversampling** — just duplicate. Simple but can overfit.
- **Random undersampling** — throw away majority rows. Loses data.
- **SMOTE** — Synthetic Minority Oversampling Technique. Generates new minority-class rows by interpolating between existing ones.

For our modest 57/43 imbalance, `class_weight='balanced'` is enough. SMOTE and undersampling are for severe imbalance (99/1, fraud detection, rare-disease diagnosis).

## Severity guide

| Ratio | Severity | Fix |
|---|---|---|
| 60/40 to 40/60 | Balanced | Nothing needed |
| 80/20 to 20/80 | Modest | `class_weight='balanced'` |
| 95/5 to 5/95 | Severe | class_weight + threshold tuning + specialized metrics (PR-AUC over ROC-AUC) |
| 99/1+ | Extreme | SMOTE, anomaly detection framing, custom loss functions |

## Why we don't just resample everything

Rebalancing changes the **base rate**. A model trained on 50/50 data will output overly confident "churn" predictions on real 57/43 data. You'd have to recalibrate the probabilities. `class_weight` avoids this — the class balance stays real, but errors on the minority class are amplified in the loss function.

---

# 8. Train/test split done right

The single most important discipline in ML. Get this wrong and your numbers lie.

## The fundamental idea

If you train on all data and evaluate on the same data, the model may have *memorized* rather than learned. To measure real predictive power, hold out data the model has never seen.

```
Full dataset (4,811 customers)
    │
    ├─► TRAIN set (80% = 3,849)  ← model trains on these
    │
    └─► TEST set (20% = 963)     ← model NEVER sees until evaluation
```

## sklearn's `train_test_split`

```python
from sklearn.model_selection import train_test_split

X_train, X_test, y_train, y_test = train_test_split(
    X, y,
    test_size=0.20,       # 20% for test
    stratify=y,           # preserve class balance in both
    random_state=42,      # reproducibility
)
```

## Stratification

Random split → by unlucky chance the test set might end up 70% churn or 40%. Metrics get fuzzy.

**Stratified split** — shuffle churners and non-churners separately, then take 20% from each. Result: train and test both have exactly 57% churn.

Always stratify for classification. `stratify=y` is the argument.

## `random_state`

Pins the randomness. Every run produces the exact same split. Essential for:
- **Reproducibility** — the reviewer sees the same numbers you did
- **Debugging** — "did my change help?" is meaningless if random noise dominates
- **Comparability** — comparing two models on the same test set

**Convention:** `random_state=42` (a Douglas Adams reference that became universal).

## Test set size

| Size | When |
|---|---|
| 20% | Standard for most projects; enough test rows for stable metrics |
| 10% | Very large datasets where even 10% is thousands of rows |
| 30% | Smaller datasets where you need more test rows to stabilize metrics |

## When simple split isn't enough

### Time-series data

If your data is time-oriented, random splitting **leaks the future into training**. Use a **temporal split**: train on the earlier period, test on the later period.

For our project, the observation/prediction window design already handles this at the *labeling* level — but if you had multiple time cutoffs, you'd want the later cutoffs held out.

### Group-based data

If you have multiple rows per entity (customer, user, patient), don't split randomly by row — the same entity could end up in both train and test. Use `GroupShuffleSplit` to keep entities together.

### K-fold cross-validation

Instead of one train/test split, do K of them:
- Split data into K equal folds
- For each fold: train on the other K-1 folds, test on this fold
- Average the K test scores

Gives more stable estimates than a single split. `sklearn.model_selection.StratifiedKFold`.

For our project we skipped CV — single split is fine for a first pass. Add it when you're tuning hyperparameters.

### Train / validation / test split (advanced)

Three-way split:
- **Train** — the model learns
- **Validation** — tune hyperparameters, pick between models
- **Test** — final honest evaluation, touched *once* at the end

If you use the test set to pick between models, you've contaminated it. The validation set exists to protect the test set.

---

# 9. The two models we used

Every ML practitioner should know both. They represent fundamentally different approaches.

## Logistic Regression

Despite the name, it's a **classification** algorithm.

### Intuition

**"Draw a straight line through feature space that best separates classes."**

For each row, compute a weighted sum of features:

```
z = w₀ + w₁·recency + w₂·frequency + w₃·monetary + ...
```

The `w`'s are the weights — that's what training learns. Positive weight = "higher value pushes toward class 1." Negative weight = "higher value pushes toward class 0."

Then squash through a **sigmoid function** to get a probability:

```
churn_probability = sigmoid(z) = 1 / (1 + e^(-z))
```

Threshold at 0.5 (typically) to get a class prediction.

### What "training" does

Adjust weights to minimize **log loss** (also called cross-entropy) on the training set. Log loss punishes confident wrong predictions more than uncertain ones. Gradient descent (or a fancier optimizer like L-BFGS) does the search.

### Strengths

- **Interpretable** — you can read each weight
- **Fast** — trains in milliseconds
- **Strong baseline** — often gets 80-90% of what fancier models get
- **Well-calibrated probabilities** by default

### Weaknesses

- **Only learns linear relationships** — a U-shaped churn pattern is invisible
- **Doesn't learn interactions** automatically (you'd have to engineer them as features)
- **Requires feature scaling**
- **Requires no missing values**

### When to use

- As a baseline in any classification project
- When interpretability matters (regulated industries, stakeholder buy-in)
- When you have limited data and worry about overfitting

## Random Forest

An **ensemble** of decision trees.

### Decision trees first — the base learner

A decision tree learns a sequence of if/then splits:

```
Is recency > 200?
├── Yes → Is frequency < 3?
│   ├── Yes → predict CHURN (probability 92%)
│   └── No  → Is monetary > 1000?
│       ├── Yes → predict NOT CHURN
│       └── No  → predict CHURN
└── No → ...
```

The algorithm greedily picks the split (feature + threshold) that best separates classes at each step. Feels like a flowchart.

**Problem:** single trees overfit — they memorize noise. A tree with enough depth can perfectly classify the training set but generalize terribly.

### The Random Forest fix — bagging + feature randomness

Grow ~100-500 trees. Each tree sees:
- **A random bootstrap sample** of the training rows (with replacement)
- **A random subset of features** at each split

Each individual tree is mediocre. But when you **average their predictions** (majority vote for classification, mean for regression), errors cancel out and the average is very strong.

**Key insight:** diversity + averaging = robustness. This is why "random" is in the name.

### Strengths

- **Handles non-linear patterns automatically** — trees carve up feature space arbitrarily
- **Learns interactions for free** — "recency > 200 AND frequency < 3" naturally emerges
- **No feature scaling needed** — splits are scale-invariant
- **Handles mixed feature types** — numeric + categorical (with encoding)
- **Gives feature importance** natively
- **Very hard to overfit badly** (single trees overfit, forests do not)

### Weaknesses

- **Less interpretable** — hundreds of trees averaged = no readable rule
- **Slower** — trains in seconds; predicts in milliseconds
- **Memory-hungry** — the whole forest lives in RAM
- **Can be beaten by gradient boosting** on tabular data (XGBoost, LightGBM)

### Key hyperparameters

- `n_estimators` — number of trees. More = better but slower. 300 is a solid default.
- `max_depth` — how deep each tree grows. `None` = grow until each leaf is pure (RF's averaging prevents overfit anyway).
- `min_samples_leaf` — smallest allowed leaf size. Set to 5+ as a mild guard.
- `class_weight='balanced'` — handles imbalance.
- `n_jobs=-1` — use all CPU cores. Free speedup.

## Other models worth knowing (context)

| Model | Strengths | When to try |
|---|---|---|
| **XGBoost / LightGBM** | State-of-the-art on tabular data | After RF, if you need more accuracy |
| **SVM** | Great for small datasets with clean boundaries | Rarely used now; largely superseded |
| **Naive Bayes** | Fast, works on text | Spam classification, quick baselines |
| **K-Nearest Neighbors** | Simplest possible ML | Small datasets, teaching |
| **Neural networks** | State-of-the-art for images, audio, text | Rarely worth it for tabular data at our scale |

## Why LR and RF together?

1. **Sanity check** — if LR gets 82% and RF gets 84%, you've mostly captured what's there. If RF gets 90% and LR gets 60%, your features have strong non-linear signal.
2. **Different failure modes** — comparing disagreements teaches you about the data.
3. **Portfolio narrative** — "I built a baseline and improved on it" reads better than "I trained one model."

For our project, LR and RF tied (0.81 ROC-AUC each). This tells us the signal is mostly linear — no need to invest in fancier models.

---

# 10. Evaluation metrics done honestly

**Measuring correctly is harder than picking a model.**

## The Confusion Matrix — foundation of everything

Every prediction on the test set falls into one of four buckets:

```
                    Actual: CHURN     Actual: NOT CHURN
Predicted CHURN     True Positive     False Positive
                       (TP)              (FP)

Predicted NOT       False Negative    True Negative
                       (FN)              (TN)
```

- **TP** — we said "churn," they really churned. 
- **TN** — we said "not churn," they really didn't. 
- **FP** — we said "churn," but they didn't. **Cost: a wasted retention email.** 
- **FN** — we said "not churn," but they did. **Cost: a lost customer.** 

Every metric below is a ratio of these four numbers.

## Accuracy (the trap metric)

```
Accuracy = (TP + TN) / (TP + TN + FP + FN)
```

**"Of all predictions, what fraction were correct?"**

**Why it lies:** with class imbalance, "always predict majority" gets high accuracy without any intelligence. For our 57/43 problem, "always churn" is 57% accurate. Meaningless.

**When it's fine:** classes are balanced AND both errors have equal cost.

## Precision — "when we alert, how often are we right?"

```
Precision = TP / (TP + FP)
```

**"Of the customers we predicted as churners, what fraction actually churned?"**

- High precision → few false alarms
- **Prioritize when:** acting on a prediction is expensive (expensive coupons, human review time)

## Recall — "of true positives, how many did we catch?"

```
Recall = TP / (TP + FN)
```

Also called: **sensitivity, true positive rate**.

**"Of the customers who actually churned, what fraction did we catch?"**

- High recall → few missed positives
- **Prioritize when:** missing a positive is expensive (losing high-value customers, missing a cancer diagnosis)

## The precision/recall trade-off

You can always dial precision UP by only predicting "positive" when very confident — but you'll miss more true positives (recall drops).

Or dial recall UP by predicting "positive" for anyone slightly suspicious — you'll cry wolf a lot (precision drops).

The model gives a **probability**; the **threshold** that turns probability into a 0/1 prediction is a business decision. Default is 0.5, but you can dial it.

## F1 — harmonic mean of precision & recall

```
F1 = 2 · (P · R) / (P + R)
```

A single number that penalizes imbalance between P and R. If either is low, F1 is low.

**When to use:** you want a single number and don't strongly prefer P or R.

**Watch out:** F1 gives P and R equal weight. If they matter differently to you, use F0.5 (weights precision) or F2 (weights recall).

## ROC curve and ROC-AUC

Plot **True Positive Rate (recall)** vs **False Positive Rate** as you sweep the classification threshold from 0 to 1.

```
      TPR = TP / (TP + FN)         (= recall)
      FPR = FP / (FP + TN)         (fraction of negatives falsely flagged)
```

**ROC curve** — the whole trade-off in one line. Bottom-left = perfect precision but zero recall. Top-right = perfect recall but zero precision. The best curves hug the top-left corner.

**ROC-AUC** = area under the curve. Single number summary.

**Interpretation:** if you take a random positive and a random negative, what's the probability the model gives the positive a higher score?

- **AUC = 0.5** — random (coin flip)
- **AUC = 1.0** — perfect
- **AUC = 0.8** — model ranks positives higher 80% of the time
- **AUC = 0.9+** — excellent

**Why beloved:** doesn't depend on the threshold. Measures *ranking quality*, which is often what you want (rank customers by risk, alert on top N).

## PR curve and PR-AUC (bonus)

Same idea but plot Precision vs Recall.

**PR-AUC is often more informative than ROC-AUC when classes are very imbalanced** (fraud detection, rare disease). ROC-AUC can look good even when a model finds mostly false positives if negatives are abundant.

For our modest 57/43 imbalance, ROC-AUC is fine.

## Which metric to prioritize?

Depends entirely on the **cost of each error type** in your business.

| Scenario | Prioritize |
|---|---|
| Expensive positive action (send coupon, human review) | Precision |
| Expensive missed positive (lost customer, missed diagnosis) | Recall |
| Balanced or unclear | F1 or ROC-AUC |
| Highly imbalanced classes | PR-AUC |
| Ranking task (top-N alerts) | ROC-AUC or Recall@K |

## The business-impact framing (most important)

Metrics abstract; money is concrete. Translate every metric into pounds.

**Random Forest on 963 test customers:**
- 429 TP → correctly retained churners → ~£100 × 429 = **£42,900 saved**
- 142 FP → wasted retention emails → ~£5 × 142 = **£710 cost**
- 118 FN → missed churners → ~£100 × 118 = **£11,800 lost**

Net value: **£30,390 on 963 customers** → **£31/customer**. Scale to 100k → **~£3.1M/year**.

This framing wins funding, buy-in, and jobs. Always end your presentation with a dollar figure.

---

# 11. Interpretation

A model you can't explain is a model you can't trust or improve.

## Feature importance

### For random forests

```python
rf.feature_importances_
```

For each feature, roughly: "how much would predictions get worse if we scrambled this column?"

Values sum to 1. Higher = more important.

### For logistic regression

```python
np.abs(lr.coef_[0])
```

The magnitude of each weight, given standardized features. Higher = bigger influence on log-odds of the positive class.

**Note:** for a fair LR comparison, features must be standardized (which our Pipeline handles). Otherwise "coefficient magnitude" is confounded with feature scale.

## What our importance rankings told us

| Rank | LR (by \|coef\|) | RF (by importance) |
|---|---|---|
| 1 | **recency_days** | **recency_days** |
| 2 | unique_products | monetary_total |
| 3 | tenure_days | unique_products |
| 4 | avg_days_between_orders | frequency |
| 5 | frequency | tenure_days |

**Both agree recency is the champion** — matches 30 years of customer analytics literature. Great sanity check.

**They differ elsewhere** — reflects the different meaning of "importance":
- LR: relative influence on log-odds (given standardized inputs)
- RF: relative improvement in predictions when the feature is used for splits

## Reading the confusion matrix

Always look at the raw four numbers before summarizing. They tell you *what kind* of errors the model makes.

```
Random Forest:
                Predicted 0   Predicted 1
    Actual 0           274           142
    Actual 1           118           429
```

Read: "of 416 actual non-churners, we mislabeled 142 as churn. Of 547 actual churners, we caught 429."

## Error analysis — where the model is wrong

Take the test rows where the model was wrong. Look at them.

- Are the errors concentrated in a customer type?
- Are they at the decision boundary (probability near 0.5)?
- Are they clearly a labeling problem?

Errors are your best guide to the next feature to engineer.

## SHAP values (advanced, worth knowing)

`shap` is a library that gives *per-prediction* explanations. For any single customer, SHAP tells you exactly which features pushed the prediction toward "churn" and which pushed toward "not churn," in exactly what magnitude.

Powerful for:
- Explaining individual decisions to stakeholders ("why did we flag this customer?")
- Auditing model fairness
- Deep error analysis

Not always necessary for a first project, but essential for any ML that touches decisions about people (loans, hiring, healthcare).

## Well-calibrated probabilities

A "well-calibrated" model has probabilities that *mean* what they say. If the model says "70% churn probability" for 1000 customers, ~700 of them should actually churn.

LR is well-calibrated by default. RF less so — tends to be overconfident. If you need to communicate probabilities to a business, calibrate with `CalibratedClassifierCV`.

---

# 12. scikit-learn engineering: Pipelines

The Pipeline pattern is what separates messy notebook ML from production-ready code.

## The problem Pipelines solve

Without a pipeline:

```python
# In training
imputer = SimpleImputer(strategy='median').fit(X_train)
X_train_imputed = imputer.transform(X_train)

scaler = StandardScaler().fit(X_train_imputed)
X_train_scaled = scaler.transform(X_train_imputed)

lr = LogisticRegression().fit(X_train_scaled, y_train)

# At prediction time (must repeat exactly the same steps in the same order)
X_new_imputed = imputer.transform(X_new)
X_new_scaled = scaler.transform(X_new_imputed)
predictions = lr.predict(X_new_scaled)
```

Error-prone. If you forget a step at prediction time, you get silently wrong results.

## With a Pipeline

```python
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression

pipeline = Pipeline([
    ("impute", SimpleImputer(strategy="median")),
    ("scale", StandardScaler()),
    ("lr", LogisticRegression(class_weight="balanced")),
])

# Train
pipeline.fit(X_train, y_train)

# Predict — all preprocessing applied automatically
predictions = pipeline.predict(X_new)
probabilities = pipeline.predict_proba(X_new)[:, 1]
```

**Every step's `.fit_transform()` runs during training in order. Every step's `.transform()` runs during prediction in order. You cannot forget a step.**

## What happens under the hood

`pipeline.fit(X_train, y_train)`:
1. Imputer fits on X_train (learns median from *train only* → no leakage)
2. Imputer transforms X_train
3. Scaler fits on the imputed X_train
4. Scaler transforms
5. LR fits on the fully-prepared data

`pipeline.predict(X_test)`:
1. Imputer transforms X_test (no re-fitting)
2. Scaler transforms
3. LR predicts

## The leakage-prevention win

Because preprocessing steps only `.fit` on training data, test data cannot contaminate the scaler/imputer. Doing this manually is a common leakage source; Pipelines make it impossible.

## Pipelines interoperate with everything else

- `cross_val_score(pipeline, X, y)` — CV runs the whole pipeline per fold
- `GridSearchCV(pipeline, params)` — tune hyperparameters of any step
- `pickle.dump(pipeline, ...)` — save the whole pipeline as one artifact

## `pickle` for saving trained models

```python
import pickle

# Save
with open("model.pkl", "wb") as f:
    pickle.dump(pipeline, f)

# Load
with open("model.pkl", "rb") as f:
    loaded_pipeline = pickle.load(f)
loaded_pipeline.predict(X_new)
```

The pickle contains the entire fitted pipeline — preprocessing steps + final model. Ship this one file to production.

**Warning:** pickle can execute arbitrary code on load. Never `pickle.load()` a file from an untrusted source.

**Alternative:** `joblib.dump` / `joblib.load` — often faster for numpy arrays. Basically interchangeable with pickle for ML models.

## ColumnTransformer — different preprocessing for different features

When you have numeric + categorical features, they need different preprocessing:

```python
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

preprocessor = ColumnTransformer([
    ("numeric", StandardScaler(), ["recency_days", "monetary_total"]),
    ("categorical", OneHotEncoder(), ["country"]),
])

pipeline = Pipeline([
    ("preprocess", preprocessor),
    ("model", RandomForestClassifier()),
])
```

Powerful. Common in real projects.

---

# 13. Common ML traps

Compiled here for future reference. Every one of these has cost someone hours or months.

## The Big Ones

### 1. Leakage (see §4)
Your metrics look amazing; production fails. Always split first, filter by cutoff, fit preprocessing on train only.

### 2. Testing on training data
Sounds obvious but happens all the time when you're moving fast. Metrics on data the model saw during training are meaningless.

### 3. Tuning on the test set
Using test performance to pick hyperparameters or the "best" model contaminates the test set. Use a separate validation set (or cross-validation on train only), then touch test *once*.

### 4. Class imbalance blindness
Reporting 95% accuracy on a 95/5 imbalanced problem. Look at precision, recall, PR-AUC. Or just look at the confusion matrix — it forces honesty.

### 5. Correlation ≠ causation
The model finds that `avg_basket_size` correlates with churn. That doesn't mean *forcing* customers into bigger baskets would prevent churn. ML tells you what predicts, not what causes.

## Smaller but real

### 6. Not handling missing values before training
Most models crash on NaN. Impute or drop before training.

### 7. Forgetting to scale for scale-sensitive models
LR, KNN, SVM all suffer. Trees don't care. Use Pipeline.

### 8. Random split on time-series data
Random shuffling on temporal data leaks the future into training. Use temporal splits.

### 9. Group leakage
Same customer in train and test → memorization not learning. Split by group.

### 10. Data drift over time
Model was trained a year ago; customer behavior has changed; predictions are silently degrading. Real ML has monitoring for this (input-distribution drift, output-distribution drift, actual performance on new labeled data).

### 11. Feature drift over time
The pipeline that produces features today is subtly different from the one that produced training features. Snapshot both; assert they match.

### 12. Not versioning data
"The model was trained on this data" — but which snapshot? Track data versions. Tools like DVC exist for this.

### 13. Over-tuning
Doing 500 hyperparameter searches on the same validation set = overfitting to validation. Use nested cross-validation for honest hyperparameter selection.

### 14. Deploying without a rollback plan
The new model got 91% F1 in offline evaluation. Deploy → live conversion rate drops. Have a way to instantly revert.

### 15. Optimizing offline metrics without measuring online outcomes
Higher F1 in your notebook doesn't guarantee higher business KPI. A/B test.

## The meta-trap

**Not understanding what you're doing.** The tutorials made it easy; you copied the code. Everything ran. You don't actually know what happened.

Every metric, every hyperparameter, every design choice — you should be able to answer "why?" If you can't, that's your next thing to learn.

---

# 14. Cheat sheets

## sklearn essentials

```python
from sklearn.model_selection import train_test_split, cross_val_score, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier, GradientBoostingClassifier
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, confusion_matrix, classification_report,
    precision_recall_curve, roc_curve,
)

# Standard split
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, stratify=y, random_state=42
)

# Pipeline
pipe = Pipeline([
    ("impute", SimpleImputer(strategy="median")),
    ("scale", StandardScaler()),
    ("model", LogisticRegression(class_weight="balanced", max_iter=1000)),
])
pipe.fit(X_train, y_train)

# Predictions
y_pred = pipe.predict(X_test)
y_prob = pipe.predict_proba(X_test)[:, 1]

# Metrics
print(classification_report(y_test, y_pred))
print(f"AUC: {roc_auc_score(y_test, y_prob):.3f}")
print(confusion_matrix(y_test, y_pred))
```

## Metric decision tree

```
Q: Is this classification or regression?

  Classification →
    Q: Balanced classes?
      Yes → accuracy is fine (plus F1 for safety)
      No →
        Q: Is one error more expensive than the other?
          FP costs more → maximize precision
          FN costs more → maximize recall
          Not sure → F1 or ROC-AUC
        Q: Highly imbalanced (>95/5)?
          Yes → PR-AUC over ROC-AUC

  Regression →
    RMSE (penalizes big errors more)
    MAE (mean absolute error, more robust to outliers)
    R² (proportion of variance explained)
    MAPE (percentage error, comparable across scales)
```

## The ML workflow checklist

- [ ] Success metric defined and tied to business outcome
- [ ] Labels precisely defined (with time window if applicable)
- [ ] Features leak-free (filtered by cutoff, no target leakage)
- [ ] Split train/test *before* any preprocessing
- [ ] Stratified split for classification
- [ ] `random_state` pinned everywhere
- [ ] Preprocessing (impute, scale, encode) in a `Pipeline`
- [ ] Class imbalance handled (`class_weight` or resampling)
- [ ] Baseline model (LR) trained first
- [ ] Second model (RF/XGBoost) trained for comparison
- [ ] Evaluated with precision, recall, F1, ROC-AUC, confusion matrix
- [ ] Feature importance inspected
- [ ] Error analysis on misclassifications
- [ ] Business impact translated to £ or business KPIs
- [ ] Model pickled for deployment

## Debugging model performance

**Very high accuracy on first try** → look for leakage
**Train performance >> test performance** → overfitting; simplify model or add regularization
**Train ≈ test but both are bad** → underfitting; add features or model complexity
**Uneven performance across classes** → class imbalance issue; check with confusion matrix
**Feature importance dominated by one feature** → could be target leakage; investigate

---

## What to review to level up

- Andrew Ng's "Machine Learning Yearning" (free) — practical ML strategy
- Sebastian Raschka's "Python Machine Learning" — solid textbook
- StatQuest on YouTube — friendly, deep explanations of the math
- Kaggle's "Learn" tutorials — hands-on practice
- Try XGBoost and LightGBM — often beats RF on tabular data
- Learn SHAP for per-prediction explanations
- Learn `optuna` for principled hyperparameter tuning
- Read a real ML production pipeline: `sklearn`'s docs, `dbt`'s docs, MLflow's docs
- Build another end-to-end project on different data (Kaggle tabular competitions)
