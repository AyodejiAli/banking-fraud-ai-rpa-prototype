"""Small RPA-style fraud case processing prototype.

The bot reads scored transactions created by the AI notebook and performs
deterministic administrative actions:
  * validate required fields;
  * select high-risk transactions;
  * create or update fraud cases;
  * prepare customer notifications;
  * record an audit trail;
  * route incomplete rows to manual review.

It intentionally uses CSV files as a simulated case-management system so the
workflow is easy to run and demonstrate without external services or API keys.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import argparse
import pandas as pd


PROJECT_DIR = Path(__file__).resolve().parent.parent

# These fields form the minimum contract between the AI output and RPA bot.
REQUIRED_COLUMNS = {
    "transaction_id",
    "customer_id",
    "customer_name",
    "customer_email",
    "amount",
    "risk_score",
    "risk_category",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_existing(path: Path, columns: list[str]) -> pd.DataFrame:
    """Load a simulated system table or create an empty table on first run."""
    if path.exists():
        return pd.read_csv(path)
    return pd.DataFrame(columns=columns)


def priority_from_score(score: float) -> str:
    """Map a high-risk probability to an operational case priority."""
    if score >= 0.90:
        return "CRITICAL"
    if score >= 0.80:
        return "HIGH"
    return "STANDARD"


def run_rpa_bot(
    scored_transactions_path: str | Path,
    output_directory: str | Path = PROJECT_DIR / "outputs",
    high_risk_threshold: float = 0.70,
) -> dict[str, int]:
    """Process high-risk model results into simulated operational records."""

    input_path = Path(scored_transactions_path)
    output_dir = Path(output_directory)
    output_dir.mkdir(parents=True, exist_ok=True)

    scored = pd.read_csv(input_path)
    missing_columns = REQUIRED_COLUMNS.difference(scored.columns)
    if missing_columns:
        raise ValueError(
            "Scored transaction file is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    cases_path = output_dir / "fraud_cases.csv"
    notifications_path = output_dir / "notifications.csv"
    audit_path = output_dir / "audit_log.csv"
    manual_path = output_dir / "manual_review.csv"

    cases = load_existing(
        cases_path,
        [
            "case_id",
            "transaction_id",
            "customer_id",
            "customer_name",
            "amount",
            "risk_score",
            "priority",
            "status",
            "created_at",
            "updated_at",
        ],
    )
    notifications = load_existing(
        notifications_path,
        [
            "notification_id",
            "case_id",
            "customer_id",
            "customer_email",
            "message",
            "status",
            "created_at",
        ],
    )
    audit = load_existing(
        audit_path,
        ["timestamp", "transaction_id", "case_id", "action", "result"],
    )
    manual_review = load_existing(
        manual_path,
        ["timestamp", "transaction_id", "reason"],
    )

    # The real automation receives only transactions meeting the RPA threshold.
    high_risk = scored.loc[
        pd.to_numeric(scored["risk_score"], errors="coerce") >= high_risk_threshold
    ].copy()

    created = updated = routed_manual = 0

    for _, transaction in high_risk.iterrows():
        transaction_id = str(transaction.get("transaction_id", "")).strip()
        required_values = [
            transaction_id,
            transaction.get("customer_id"),
            transaction.get("customer_name"),
            transaction.get("customer_email"),
            transaction.get("amount"),
            transaction.get("risk_score"),
        ]

        # Incomplete records are preserved for human review instead of discarded.
        if any(pd.isna(value) or str(value).strip() == "" for value in required_values):
            manual_review.loc[len(manual_review)] = {
                "timestamp": utc_now(),
                "transaction_id": transaction_id or "UNKNOWN",
                "reason": "Required case information is missing",
            }
            audit.loc[len(audit)] = {
                "timestamp": utc_now(),
                "transaction_id": transaction_id or "UNKNOWN",
                "case_id": "",
                "action": "VALIDATE_INPUT",
                "result": "ROUTED_TO_MANUAL_REVIEW",
            }
            routed_manual += 1
            continue

        risk_score = float(transaction["risk_score"])
        # Re-running the bot updates an existing case instead of duplicating it.
        match = cases.index[cases["transaction_id"].astype(str) == transaction_id]

        if len(match):
            case_index = match[0]
            case_id = str(cases.at[case_index, "case_id"])
            cases.at[case_index, "risk_score"] = round(risk_score, 4)
            cases.at[case_index, "priority"] = priority_from_score(risk_score)
            cases.at[case_index, "status"] = "REQUIRES_ANALYST_REVIEW"
            cases.at[case_index, "updated_at"] = utc_now()
            action = "UPDATE_EXISTING_CASE"
            updated += 1
        else:
            case_id = f"FC-{len(cases) + 1:05d}"
            timestamp = utc_now()
            cases.loc[len(cases)] = {
                "case_id": case_id,
                "transaction_id": transaction_id,
                "customer_id": transaction["customer_id"],
                "customer_name": transaction["customer_name"],
                "amount": round(float(transaction["amount"]), 2),
                "risk_score": round(risk_score, 4),
                "priority": priority_from_score(risk_score),
                "status": "REQUIRES_ANALYST_REVIEW",
                "created_at": timestamp,
                "updated_at": timestamp,
            }
            action = "CREATE_NEW_CASE"
            created += 1

        notification_id = f"NT-{len(notifications) + 1:05d}"
        notifications.loc[len(notifications)] = {
            "notification_id": notification_id,
            "case_id": case_id,
            "customer_id": transaction["customer_id"],
            "customer_email": transaction["customer_email"],
            "message": (
                f"Transaction {transaction_id} has been temporarily held "
                "for a security review."
            ),
            "status": "PREPARED",
            "created_at": utc_now(),
        }
        audit.loc[len(audit)] = {
            "timestamp": utc_now(),
            "transaction_id": transaction_id,
            "case_id": case_id,
            "action": action,
            "result": "SUCCESS",
        }

    # Persist the four CSV files that simulate connected operational systems.
    cases.to_csv(cases_path, index=False)
    notifications.to_csv(notifications_path, index=False)
    audit.to_csv(audit_path, index=False)
    manual_review.to_csv(manual_path, index=False)

    return {
        "high_risk_received": len(high_risk),
        "cases_created": created,
        "cases_updated": updated,
        "manual_review": routed_manual,
        "notifications_prepared": created + updated,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the fraud-case RPA prototype")
    parser.add_argument("scored_transactions", help="Path to the AI scored CSV")
    parser.add_argument("--output-dir", default=str(PROJECT_DIR / "outputs"))
    parser.add_argument("--threshold", type=float, default=0.70)
    args = parser.parse_args()

    summary = run_rpa_bot(
        args.scored_transactions,
        output_directory=args.output_dir,
        high_risk_threshold=args.threshold,
    )
    print("RPA run complete")
    for key, value in summary.items():
        print(f"{key}: {value}")
