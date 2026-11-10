import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, "/scripts")

from scripts.generate_sample_data import generate_transactions


def test_generator_is_deterministic():
    first = list(generate_transactions(100, seed=42))
    second = list(generate_transactions(100, seed=42))

    assert first == second
    assert len(first) == 100


def test_transaction_signs():
    records = generate_transactions(1000)

    for record in records:
        amount = Decimal(record["amount"])

        if record["transaction_type"] == "expense":
            assert amount < 0
        else:
            assert amount > 0


def test_source_ids_are_unique():
    records = list(generate_transactions(1000))

    ids = [
        record["source_transaction_id"]
        for record in records
    ]

    assert len(ids) == len(set(ids))
