from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

import torch
from django.conf import settings
from torch import nn
from torch.utils.data import DataLoader

from ai_service.models import BehaviorEvent, ModelArtifact

from .dataset import BehaviorSequenceDataset, build_vocab, generate_training_samples
from .model import NextProductLSTM


def _model_artifact_path() -> Path:
    model_dir = Path(settings.BASE_DIR) / "data" / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    return model_dir / "lstm_latest.pt"


def _load_behavior_rows() -> list[dict]:
    rows = (
        BehaviorEvent.objects.filter(
            event_type__in=[
                BehaviorEvent.EVENT_VIEW,
                BehaviorEvent.EVENT_CLICK,
                BehaviorEvent.EVENT_PURCHASE,
            ]
        )
        .order_by("user_id", "occurred_at")
        .values("user_id", "product_id")
    )
    return list(rows)


def _group_sequences(rows: list[dict]) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        grouped[row["user_id"]].append(row["product_id"])
    return grouped


def train_lstm_from_behavior_events(
    sequence_length: int = 5,
    epochs: int = 5,
    batch_size: int = 64,
    lr: float = 1e-3,
) -> dict:
    rows = _load_behavior_rows()
    if len(rows) < 30:
        return {"status": "skipped", "reason": "not_enough_events", "event_count": len(rows)}

    product_ids = [row["product_id"] for row in rows]
    product_to_token, token_to_product = build_vocab(product_ids)

    user_sequences = _group_sequences(rows)
    x_data, y_data = generate_training_samples(
        user_sequences=user_sequences,
        product_to_token=product_to_token,
        sequence_length=sequence_length,
    )

    if len(x_data) < 20:
        return {"status": "skipped", "reason": "not_enough_sequences", "sequence_count": len(x_data)}

    dataset = BehaviorSequenceDataset(x_data, y_data)
    dataloader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = NextProductLSTM(vocab_size=len(product_to_token) + 1).to(device)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)

    last_loss = 0.0
    model.train()
    for _ in range(epochs):
        epoch_loss = 0.0
        for x_batch, y_batch in dataloader:
            x_batch = x_batch.to(device)
            y_batch = y_batch.to(device)

            optimizer.zero_grad()
            logits = model(x_batch)
            loss = criterion(logits, y_batch)
            loss.backward()
            optimizer.step()

            epoch_loss += loss.item()

        last_loss = epoch_loss / max(len(dataloader), 1)

    artifact_path = _model_artifact_path()
    checkpoint = {
        "state_dict": model.state_dict(),
        "product_to_token": product_to_token,
        "token_to_product": token_to_product,
        "sequence_length": sequence_length,
        "trained_at": datetime.utcnow().isoformat(),
    }
    torch.save(checkpoint, artifact_path)

    ModelArtifact.objects.filter(name="lstm_next_product", is_active=True).update(is_active=False)
    ModelArtifact.objects.create(
        name="lstm_next_product",
        version=datetime.utcnow().strftime("%Y%m%d%H%M%S"),
        artifact_path=str(artifact_path),
        metadata={"sequence_length": sequence_length, "vocab_size": len(product_to_token)},
        metrics={"loss": round(last_loss, 6), "samples": len(dataset)},
        is_active=True,
    )

    return {
        "status": "ok",
        "loss": round(last_loss, 6),
        "samples": len(dataset),
        "artifact_path": str(artifact_path),
    }


def _load_active_checkpoint() -> dict | None:
    artifact = (
        ModelArtifact.objects.filter(name="lstm_next_product", is_active=True)
        .order_by("-created_at")
        .first()
    )
    if not artifact:
        return None

    artifact_file = Path(artifact.artifact_path)
    if not artifact_file.exists():
        return None

    return torch.load(artifact_file, map_location="cpu")


def predict_next_products(product_history: list[int], top_k: int = 10) -> list[dict]:
    checkpoint = _load_active_checkpoint()
    if not checkpoint:
        return []

    product_to_token = checkpoint["product_to_token"]
    token_to_product = checkpoint["token_to_product"]
    sequence_length = checkpoint["sequence_length"]

    tokenized = [product_to_token[p] for p in product_history if p in product_to_token]
    if len(tokenized) < sequence_length:
        return []

    seq = tokenized[-sequence_length:]
    x_tensor = torch.tensor([seq], dtype=torch.long)

    model = NextProductLSTM(vocab_size=len(product_to_token) + 1)
    model.load_state_dict(checkpoint["state_dict"])
    model.eval()

    with torch.no_grad():
        logits = model(x_tensor)
        probs = torch.softmax(logits, dim=-1).squeeze(0)
        top_probs, top_indices = torch.topk(probs, k=min(top_k, probs.size(0)))

    predictions = []
    for prob, token in zip(top_probs.tolist(), top_indices.tolist()):
        product_id = token_to_product.get(token)
        if not product_id:
            continue
        predictions.append({"product_id": product_id, "score": float(prob)})
    return predictions
