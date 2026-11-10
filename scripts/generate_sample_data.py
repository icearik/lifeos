
import argparse
import csv
import random
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path


MERCHANTS = {
    "Groceries": ["Whole Foods", "Walmart", "Trader Joe's"],
    "Dining": ["Chipotle", "Local Cafe", "Pizza Shop"],
    "Transportation": ["Shell", "Chevron", "Parking Garage"],
    "Entertainment": ["Movie Theater", "Concert Venue"],
    "Shopping": ["Electronics Store", "Clothing Shop"],
    "Income": ["Employer Payroll"],
}


def generate_transactions(count: int, seed: int = 42):
    rng = random.Random(seed)
    start_date = date(2026, 1, 1)
    categories = list(MERCHANTS.keys())

    for index in range(count):
        category = rng.choices(
            categories,
            weights=[25, 20, 15, 10, 20, 10],
            k=1,
        )[0]

        merchant = rng.choice(MERCHANTS[category])

        if category == "Income":
            amount = Decimal(str(rng.randint(1500, 3000)))
            transaction_type = "income"
        else:
            amount = -Decimal(
                str(round(rng.uniform(5, 250), 2))
            )
            transaction_type = "expense"

        transaction_date = start_date + timedelta(
            days=rng.randint(0, 300)
        )

        yield {
            "source_transaction_id": str(
                uuid.uuid5(
                    uuid.NAMESPACE_DNS,
                    f"lifeos-sample-{seed}-{index}",
                )
            ),
            "transaction_date": transaction_date.isoformat(),
            "description": merchant,
            "merchant": merchant,
            "amount": f"{amount:.2f}",
            "currency": "USD",
            "category": category,
            "transaction_type": transaction_type,
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--output",
        default="data/synthetic/transactions.csv",
    )
    args = parser.parse_args()

    if args.count < 1:
        parser.error("--count must be positive")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    records = generate_transactions(args.count, args.seed)

    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "source_transaction_id",
                "transaction_date",
                "description",
                "merchant",
                "amount",
                "currency",
                "category",
                "transaction_type",
            ],
        )
        writer.writeheader()
        writer.writerows(records)

    print(f"Generated {args.count} records: {output}")


if __name__ == "__main__":
    main()
