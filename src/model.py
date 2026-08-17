"""
Train and evaluate churn-prediction models.

Loads the `features` table (built by src/features.py), splits into train/test,
trains two models (logistic regression baseline + random forest), evaluates,
prints a comparison, and saves the models to data/processed/.

Design decisions (locked):
    - test_size = 0.20, stratified on is_churned, random_state = 42
    - Missing values in avg_days_between_orders → median-impute
      (fit on train only to avoid leakage)
    - Logistic regression: pipeline (SimpleImputer + StandardScaler + LR)
      class_weight='balanced' to handle 57%/43% imbalance
    - Random forest: pipeline (SimpleImputer + RF)
      no scaling needed (splits are scale-invariant)
      class_weight='balanced', n_estimators=300

Usage:
    python -m src.model
"""

import logging
import pickle
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, confusion_matrix,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "processed" / "retail.db"
MODEL_DIR = PROJECT_ROOT / "data" / "processed"

TEST_SIZE = 0.20
RANDOM_STATE = 42

# The features we feed the model. Excludes customer_id (an identifier, not a
# feature) and is_churned (the label we're predicting).
FEATURE_COLUMNS = [
    "recency_days", "frequency",
    "monetary_total", "monetary_avg_per_invoice",
    "tenure_days", "days_since_first_purchase",
    "avg_basket_size", "unique_products",
    "weekend_order_ratio", "avg_days_between_orders",
    "is_single_purchase",
]
LABEL_COLUMN = "is_churned"


# ---------------------------------------------------------------------------
# A small container to hold everything about a trained model
# ---------------------------------------------------------------------------
@dataclass
class ModelResult:
    name: str
    pipeline: Pipeline
    metrics: dict
    confusion: np.ndarray
    feature_importances: pd.Series | None = None


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
def load_features() -> tuple[pd.DataFrame, pd.Series]:
    """Read the features table from SQLite and split into X (features) and y (label)."""
    logger.info("Loading features table...")
    engine = create_engine(f"sqlite:///{DB_PATH}", future=True)
    df = pd.read_sql("SELECT * FROM features", engine)

    X = df[FEATURE_COLUMNS].copy()
    y = df[LABEL_COLUMN].copy()

    logger.info("  X shape: %s   y shape: %s   churn rate: %.1f%%",
                X.shape, y.shape, y.mean() * 100)
    return X, y


# ---------------------------------------------------------------------------
# Train / test split
# ---------------------------------------------------------------------------
def split(X: pd.DataFrame, y: pd.Series):
    """Stratified 80/20 split. Prints the class balance in each set."""
    X_train, X_test, y_train, y_test = train_test_split(
        X, y,
        test_size=TEST_SIZE,
        stratify=y,             # preserve churn ratio in each split
        random_state=RANDOM_STATE,
    )
    logger.info("  train: %d rows (churn %.1f%%)   test: %d rows (churn %.1f%%)",
                len(X_train), y_train.mean() * 100,
                len(X_test),  y_test.mean() * 100)
    return X_train, X_test, y_train, y_test


# ---------------------------------------------------------------------------
# Model builders
# ---------------------------------------------------------------------------
def build_logistic_pipeline() -> Pipeline:
    """SimpleImputer -> StandardScaler -> LogisticRegression, chained."""
    return Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
        ("lr", LogisticRegression(
            class_weight="balanced",
            max_iter=1000,            # up from default 100; ours converges slowly
            random_state=RANDOM_STATE,
        )),
    ])


def build_forest_pipeline() -> Pipeline:
    """SimpleImputer -> RandomForestClassifier. No scaling needed for trees."""
    return Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("rf", RandomForestClassifier(
            n_estimators=300,          # 300 trees
            max_depth=None,            # let trees grow; RF's averaging prevents overfit
            min_samples_leaf=5,        # small guard against overfit on tiny leaves
            class_weight="balanced",
            n_jobs=-1,                 # use all CPU cores
            random_state=RANDOM_STATE,
        )),
    ])


# ---------------------------------------------------------------------------
# Training + evaluation
# ---------------------------------------------------------------------------
def train_and_evaluate(name: str, pipeline: Pipeline,
                       X_train, X_test, y_train, y_test,
                       feature_names: list[str]) -> ModelResult:
    logger.info("Training %s...", name)
    pipeline.fit(X_train, y_train)

    # Predictions on the (untouched) test set
    y_pred = pipeline.predict(X_test)
    y_prob = pipeline.predict_proba(X_test)[:, 1]  # probability of class 1

    metrics = {
        "accuracy":  accuracy_score(y_test, y_pred),
        "precision": precision_score(y_test, y_pred),
        "recall":    recall_score(y_test, y_pred),
        "f1":        f1_score(y_test, y_pred),
        "roc_auc":   roc_auc_score(y_test, y_prob),
    }
    confusion = confusion_matrix(y_test, y_pred)

    # Feature importance: RF exposes it natively; LR uses |coefficient|.
    importances = None
    final_step = pipeline.steps[-1][1]
    if hasattr(final_step, "feature_importances_"):
        importances = pd.Series(
            final_step.feature_importances_, index=feature_names
        ).sort_values(ascending=False)
    elif hasattr(final_step, "coef_"):
        importances = pd.Series(
            np.abs(final_step.coef_[0]), index=feature_names
        ).sort_values(ascending=False)

    return ModelResult(
        name=name, pipeline=pipeline, metrics=metrics,
        confusion=confusion, feature_importances=importances,
    )


def print_results(result: ModelResult) -> None:
    print(f"\n=== {result.name} ===")
    for metric_name, value in result.metrics.items():
        print(f"  {metric_name:>10s}: {value:.4f}")
    print("  confusion matrix:")
    print("                Predicted 0   Predicted 1")
    tn, fp, fn, tp = result.confusion.ravel()
    print(f"    Actual 0    {tn:>10d}    {fp:>10d}")
    print(f"    Actual 1    {fn:>10d}    {tp:>10d}")
    if result.feature_importances is not None:
        print("  top features:")
        for feat, val in result.feature_importances.head(10).items():
            print(f"    {feat:<28s}  {val:.4f}")


def save_model(result: ModelResult) -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"model_{result.name.lower().replace(' ', '_')}.pkl"
    path = MODEL_DIR / filename
    with open(path, "wb") as f:
        pickle.dump(result.pipeline, f)
    logger.info("  saved -> %s", path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    try:
        X, y = load_features()
        X_train, X_test, y_train, y_test = split(X, y)

        results = []
        for name, builder in [
            ("Logistic Regression", build_logistic_pipeline),
            ("Random Forest",       build_forest_pipeline),
        ]:
            r = train_and_evaluate(
                name, builder(),
                X_train, X_test, y_train, y_test,
                FEATURE_COLUMNS,
            )
            results.append(r)
            print_results(r)
            save_model(r)

        # Side-by-side summary
        print("\n=== Summary ===")
        summary = pd.DataFrame({r.name: r.metrics for r in results}).T
        print(summary.round(4).to_string())

    except Exception:
        logger.exception("Modeling failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
