"""Create a small webpage demo sample from genuine creditcard.csv rows.

The script scores the complete dataset with the notebook's trained model and
selects real rows representing:
  * high-risk confirmed fraud;
  * medium-risk borderline transactions;
  * low-risk legitimate transactions.

No transaction values are invented or modified.
"""

from pathlib import Path
import joblib
import numpy as np
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = PROJECT_DIR / "outputs" / "fraud_model.joblib"
OUTPUT_PATH = PROJECT_DIR / "data" / "sample_transactions.csv"


def find_dataset() -> Path:
    """Return the first supported location containing the source dataset."""
    candidates = [
        PROJECT_DIR / "data" / "creditcard.csv",
        PROJECT_DIR / "creditcard.csv",
        PROJECT_DIR.parent / "recovered" / "creditcard.csv",
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(
        "creditcard.csv was not found. Put it in the project data folder."
    )


def main() -> None:
    """Score the dataset and select representative rows for the webpage."""
    dataset_path = find_dataset()
    model = joblib.load(MODEL_PATH)
    transactions = pd.read_csv(dataset_path)

    # Preserve the model's training order: Time, PCA features, then Amount.
    feature_columns = ["Time", *[f"V{i}" for i in range(1, 29)], "Amount"]
    probabilities = model.predict_proba(transactions[feature_columns])[:, 1]

    scored = transactions.copy()
    scored.insert(0, "source_row", np.arange(len(scored), dtype=int))
    scored.insert(1, "model_risk_score", probabilities)

    # Select strong fraud, borderline, and strong legitimate examples.
    high_fraud = scored[scored["Class"] == 1].nlargest(10, "model_risk_score")
    low_legitimate = scored[scored["Class"] == 0].nsmallest(10, "model_risk_score")

    remaining = scored.drop(index=high_fraud.index.union(low_legitimate.index))
    borderline = remaining.iloc[
        np.argsort(np.abs(remaining["model_risk_score"].to_numpy() - 0.50))[:10]
    ]

    # Keep output ordered by descending risk for predictable presentation.
    demo_sample = (
        pd.concat([high_fraud, borderline, low_legitimate], ignore_index=True)
        .sort_values("model_risk_score", ascending=False)
        .reset_index(drop=True)
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    demo_sample.to_csv(OUTPUT_PATH, index=False)

    print(f"Source dataset: {dataset_path}")
    print(f"Saved {len(demo_sample)} genuine rows to {OUTPUT_PATH}")
    print(
        demo_sample[["source_row", "Amount", "Class", "model_risk_score"]]
        .head()
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
