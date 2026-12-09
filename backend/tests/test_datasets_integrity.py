"""Engineering integrity tests for the sample banking datasets."""

import csv
from datetime import date, datetime
from pathlib import Path

DATASETS_DIR = Path(__file__).resolve().parents[2] / "database" / "datasets"


def _load_csv(filename: str) -> list[dict[str, str]]:
    with (DATASETS_DIR / filename).open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def test_distinct_datasets_exist_and_have_valid_foreign_keys() -> None:
    branches = _load_csv("branches.csv")
    customers = _load_csv("customer_information.csv")
    onboardings = _load_csv("customer_onboarding.csv")
    transactions = _load_csv("transactions.csv")

    assert len(branches) == 8
    assert len(customers) == 64
    assert len(onboardings) == 64
    assert len(transactions) == 90

    branch_ids = {b["branch_id"] for b in branches}
    customer_map = {c["customer_id"]: c for c in customers}

    # Foreign key & temporal checks for Onboarding Applications
    for row in onboardings:
        assert row["customer_id"] in customer_map
        assert row["branch_id"] in branch_ids
        assert row["branch_id"] == customer_map[row["customer_id"]]["branch_id"]

        app_dt = date.fromisoformat(row["application_date"])
        if row["decision_date"]:
            dec_dt = date.fromisoformat(row["decision_date"])
            assert dec_dt >= app_dt

    # Foreign key, status, positive amount & temporal checks for Transactions
    for tx in transactions:
        assert tx["customer_id"] in customer_map
        assert tx["branch_id"] in branch_ids
        cust = customer_map[tx["customer_id"]]
        assert cust["onboarding_status"] == "Approved"
        assert float(tx["amount"]) > 0

        tx_dt = datetime.fromisoformat(tx["transaction_date"]).date()
        onb_dt = date.fromisoformat(cust["onboarding_date"])
        assert tx_dt >= onb_dt
