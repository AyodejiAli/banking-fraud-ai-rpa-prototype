"""Refresh every generated data file used by the static simulation."""

from pathlib import Path

from build_web_data import main as build_web_data
from prepare_web_sample import main as prepare_web_sample


PROJECT_DIR = Path(__file__).resolve().parent.parent
REQUIRED_INPUTS = [
    PROJECT_DIR / "data" / "creditcard.csv",
    PROJECT_DIR / "outputs" / "fraud_model.joblib",
]


def main() -> None:
    """Re-score source rows and rebuild the JavaScript transaction payload."""

    # Validate prerequisites before changing generated simulation data.
    missing = [path for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        formatted = "\n".join(f"- {path}" for path in missing)
        raise FileNotFoundError(
            "The simulation cannot be refreshed because these inputs are missing:\n"
            + formatted
            + "\nRun the notebook first to create the saved model."
        )

    # Link the saved model to representative rows from creditcard.csv.
    print("1/2 Scoring and selecting genuine dataset transactions...")
    prepare_web_sample()
    # Convert the compact CSV into data the static page can load directly.
    print("2/2 Linking the selected transactions to the webpage...")
    build_web_data()
    print("Simulation data is refreshed and ready in web_demo/index.html.")


if __name__ == "__main__":
    main()