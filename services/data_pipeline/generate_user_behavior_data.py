from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

OUTPUT_FILE = Path("data/raw/data_user500.csv")
TOTAL_USERS = 500
ACTIONS = [
    "view",
    "click",
    "add_to_cart",
    "remove_from_cart",
    "wishlist",
    "compare",
    "checkout",
    "purchase",
]
PRODUCT_IDS = [f"P{idx:04d}" for idx in range(1, 13)]


def generate_rows(seed: int = 42) -> list[list[str]]:
    random.seed(seed)
    rows: list[list[str]] = []
    start = datetime(2026, 1, 1, 8, 0, 0)

    # Guarantee all 8 actions appear at least once.
    for i, action in enumerate(ACTIONS):
        ts = start + timedelta(minutes=i)
        rows.append(["U0001", random.choice(PRODUCT_IDS), action, ts.isoformat()])

    for user_idx in range(1, TOTAL_USERS + 1):
        user_id = f"U{user_idx:04d}"
        events = random.randint(18, 32)
        current = start + timedelta(days=random.randint(0, 45), minutes=random.randint(0, 1200))

        for _ in range(events):
            action = random.choices(
                population=ACTIONS,
                weights=[30, 22, 14, 4, 8, 6, 10, 6],
                k=1,
            )[0]
            product_id = random.choice(PRODUCT_IDS)
            current += timedelta(minutes=random.randint(1, 180))
            rows.append([user_id, product_id, action, current.isoformat()])

    rows.sort(key=lambda r: (r[0], r[3]))
    return rows


def main() -> None:
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    rows = generate_rows()

    with OUTPUT_FILE.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["user_id", "product_id", "action", "timestamp"])
        writer.writerows(rows)

    print(f"Generated {len(rows)} rows at {OUTPUT_FILE}")
    print(f"Users: {TOTAL_USERS}")
    print(f"Actions: {', '.join(ACTIONS)}")


if __name__ == "__main__":
    main()
