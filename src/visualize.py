"""
Generate the portfolio charts for the churn project.

Loads the trained models (from Phase 4) + the features table, regenerates the
same train/test split, then produces PNG charts into docs/figures/.

Usage:
    python -m src.visualize
"""

import logging
import pickle
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # non-interactive backend; must be set before pyplot import
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sqlalchemy import create_engine

from src.model import (
    DB_PATH, FEATURE_COLUMNS, LABEL_COLUMN,
    RANDOM_STATE, TEST_SIZE,
)
import seaborn as sns
from sklearn.metrics import confusion_matrix, roc_auc_score, roc_curve
from sklearn.model_selection import train_test_split

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "docs" / "figures"


# ---------------------------------------------------------------------------
# Loading helpers
# ---------------------------------------------------------------------------
def load_data_and_models():
    """Return (X_train, X_test, y_train, y_test, models_dict, features_df)."""
    engine = create_engine(f"sqlite:///{DB_PATH}", future=True)
    df = pd.read_sql("SELECT * FROM features", engine)

    X = df[FEATURE_COLUMNS].copy()
    y = df[LABEL_COLUMN].copy()

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, stratify=y, random_state=RANDOM_STATE,
    )

    models = {}
    for name, filename in [
        ("Logistic Regression", "model_logistic_regression.pkl"),
        ("Random Forest",       "model_random_forest.pkl"),
    ]:
        with open(MODEL_DIR / filename, "rb") as f:
            models[name] = pickle.load(f)

    return X_train, X_test, y_train, y_test, models, df


# ---------------------------------------------------------------------------
# Chart 1: Feature importance (Random Forest)
# ---------------------------------------------------------------------------
def plot_feature_importance(model, feature_names: list[str], out_path: Path) -> None:
    """Horizontal bar chart of RF feature importances, sorted high -> low."""
    rf = model.named_steps["rf"]
    importances = pd.Series(rf.feature_importances_, index=feature_names)
    importances = importances.sort_values(ascending=True)  # ascending → biggest at top in barh

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(importances.index, importances.values, color="steelblue")
    ax.set_xlabel("Importance (Gini)")
    ax.set_title("Random Forest — Feature Importance")

    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("  saved -> %s", out_path)


# ---------------------------------------------------------------------------
# Chart 2: ROC curve (both models overlaid)
# ---------------------------------------------------------------------------
def plot_roc_curves(models: dict, X_test, y_test, out_path: Path) -> None:
    """Overlay ROC curves for every model in `models`, plus the diagonal baseline."""
    fig, ax = plt.subplots(figsize=(6, 6))

    for name, pipeline in models.items():
        y_prob = pipeline.predict_proba(X_test)[:, 1]
        fpr, tpr, _ = roc_curve(y_test, y_prob)
        auc = roc_auc_score(y_test, y_prob)
        ax.plot(fpr, tpr, label=f"{name} (AUC = {auc:.3f})")

    ax.plot([0, 1], [0, 1], linestyle="--", color="gray", label="Random (AUC = 0.500)")

    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("ROC Curves — Churn Model Comparison")
    ax.legend(loc="lower right")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("  saved -> %s", out_path)


# ---------------------------------------------------------------------------
# Chart 3: Confusion matrix heatmap (Random Forest)
# ---------------------------------------------------------------------------
def plot_confusion_matrix(model, X_test, y_test, out_path: Path) -> None:
    """Annotated heatmap of the RF confusion matrix on the test set."""
    y_pred = model.predict(X_test)
    cm = confusion_matrix(y_test, y_pred)

    fig, ax = plt.subplots(figsize=(5, 4))
    sns.heatmap(
        cm, annot=True, fmt="d", cmap="Blues", cbar=False,
        xticklabels=["Predicted stay", "Predicted churn"],
        yticklabels=["Actual stay",    "Actual churn"],
        ax=ax,
    )
    ax.set_title("Random Forest — Confusion Matrix (Test Set)")

    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("  saved -> %s", out_path)


# ---------------------------------------------------------------------------
# Chart 4: Churn rate by RFM quartile
# ---------------------------------------------------------------------------
def plot_churn_by_rfm(df: pd.DataFrame, out_path: Path) -> None:
    """Three side-by-side bar charts: churn rate across quartiles of R, F, M."""
    dimensions = [
        ("recency_days",   "Recency (days since last purchase)", False),
        ("frequency",      "Frequency (# of orders)",            True),
        ("monetary_total", "Monetary (£ total spend)",           True),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(15, 4))

    for ax, (col, title, higher_is_better) in zip(axes, dimensions):
        # Cut the column into 4 equal-size buckets (quartiles).
        quartiles = pd.qcut(df[col], q=4, duplicates="drop")
        churn_rate = df.groupby(quartiles, observed=True)["is_churned"].mean() * 100

        n_bins = len(churn_rate)
        bin_labels = [f"Q{i+1}" for i in range(n_bins)]

        low_color  = "#2ecc71" if higher_is_better else "#e74c3c"
        high_color = "#e74c3c" if higher_is_better else "#2ecc71"
        colors = [low_color] + ["#f1c40f"] * (n_bins - 2) + [high_color] if n_bins >= 2 else [low_color]

        ax.bar(bin_labels, churn_rate.values, color=colors)
        ax.set_title(title)
        ax.set_ylabel("Churn rate (%)")
        ax.set_ylim(0, 100)
        for i, v in enumerate(churn_rate.values):
            ax.text(i, v + 2, f"{v:.0f}%", ha="center", fontsize=9)

    fig.suptitle("Churn Rate by RFM Quartile", fontsize=14, y=1.02)
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    logger.info("  saved -> %s", out_path)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    try:
        X_train, X_test, y_train, y_test, models, df = load_data_and_models()

        plot_feature_importance(
            models["Random Forest"], FEATURE_COLUMNS,
            FIGURES_DIR / "feature_importance.png",
        )
        plot_roc_curves(
            models, X_test, y_test,
            FIGURES_DIR / "roc_curves.png",
        )
        plot_confusion_matrix(
            models["Random Forest"], X_test, y_test,
            FIGURES_DIR / "confusion_matrix.png",
        )
        plot_churn_by_rfm(
            df, FIGURES_DIR / "churn_by_rfm.png",
        )
    except Exception:
        logger.exception("Visualization failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
