from collections import defaultdict
from typing import Any

import torch
from torch.utils.data import Dataset


class BehaviorSequenceDataset(Dataset):
    def __init__(self, sequences: list[list[int]], targets: list[int]):
        self.sequences = sequences
        self.targets = targets

    def __len__(self) -> int:
        return len(self.sequences)

    def __getitem__(self, idx: int):
        return torch.tensor(self.sequences[idx], dtype=torch.long), torch.tensor(
            self.targets[idx], dtype=torch.long
        )


def build_vocab(product_ids: list[int]) -> tuple[dict[int, int], dict[int, int]]:
    unique_products = sorted(set(product_ids))
    product_to_token = {product_id: index + 1 for index, product_id in enumerate(unique_products)}
    token_to_product = {token: product_id for product_id, token in product_to_token.items()}
    return product_to_token, token_to_product


def build_user_product_sequences(events: list[dict[str, Any]]) -> dict[str, list[int]]:
    grouped = defaultdict(list)
    for event in events:
        grouped[event["user_id"]].append(event["product_id"])
    return grouped


def generate_training_samples(
    user_sequences: dict[str, list[int]],
    product_to_token: dict[int, int],
    sequence_length: int = 5,
) -> tuple[list[list[int]], list[int]]:
    sequences = []
    targets = []

    for product_ids in user_sequences.values():
        tokenized = [product_to_token[p] for p in product_ids if p in product_to_token]
        if len(tokenized) < sequence_length + 1:
            continue

        for idx in range(len(tokenized) - sequence_length):
            seq = tokenized[idx : idx + sequence_length]
            target = tokenized[idx + sequence_length]
            sequences.append(seq)
            targets.append(target)

    return sequences, targets
