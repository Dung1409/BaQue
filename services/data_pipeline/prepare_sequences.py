from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

INPUT_FILE = Path("data/raw/data_user500.csv")
OUTPUT_FILE = Path("data/processed/sequence_dataset.jsonl")
META_FILE = Path("data/processed/sequence_meta.json")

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
ACTION_TO_IDX = {action: idx for idx, action in enumerate(ACTIONS)}
WINDOW_SIZE = 5


def load_rows() -> list[dict[str, str]]:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_FILE}")

    with INPUT_FILE.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    rows.sort(key=lambda r: (r["user_id"], r["timestamp"]))
    return rows


def build_sequences(rows: list[dict[str, str]]) -> list[dict]:
    per_user: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        per_user[row["user_id"]].append(row)

    dataset: list[dict] = []

    for user_id, events in per_user.items():
        action_ids = [ACTION_TO_IDX[e["action"]] for e in events]
        product_ids = [e["product_id"] for e in events]
        timestamps = [e["timestamp"] for e in events]

        if len(action_ids) <= WINDOW_SIZE:
            continue

        for i in range(len(action_ids) - WINDOW_SIZE):
            x_actions = action_ids[i : i + WINDOW_SIZE]
            y_action = action_ids[i + WINDOW_SIZE]

            dataset.append(
                {
                    "user_id": user_id,
                    "x_actions": x_actions,
                    "x_products": product_ids[i : i + WINDOW_SIZE],
                    "x_timestamps": timestamps[i : i + WINDOW_SIZE],
                    "y_action": y_action,
                }
            )

    return dataset


def split_users(user_ids: list[str]) -> tuple[set[str], set[str], set[str]]:
    sorted_ids = sorted(set(user_ids))
    n = len(sorted_ids)

    train_end = int(n * 0.7)
    val_end = int(n * 0.85)

    train_users = set(sorted_ids[:train_end])
    val_users = set(sorted_ids[train_end:val_end])
    test_users = set(sorted_ids[val_end:])
    return train_users, val_users, test_users


def main() -> None:
    rows = load_rows()
    dataset = build_sequences(rows)

    train_users, val_users, test_users = split_users([row["user_id"] for row in rows])

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    counts = {"train": 0, "val": 0, "test": 0}

    with OUTPUT_FILE.open("w", encoding="utf-8") as f:
        for item in dataset:
            if item["user_id"] in train_users:
                split = "train"
            elif item["user_id"] in val_users:
                split = "val"
            else:
                split = "test"

            item["split"] = split
            counts[split] += 1
            f.write(json.dumps(item, ensure_ascii=False) + "\n")

    meta = {
        "window_size": WINDOW_SIZE,
        "num_actions": len(ACTIONS),
        "actions": ACTIONS,
        "samples": len(dataset),
        "split_counts": counts,
    }

    with META_FILE.open("w", encoding="utf-8") as mf:
        json.dump(meta, mf, ensure_ascii=False, indent=2)

    print(f"Prepared sequence dataset: {OUTPUT_FILE}")
    print(json.dumps(meta, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
