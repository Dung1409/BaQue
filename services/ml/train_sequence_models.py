from __future__ import annotations

import argparse
import importlib
import json
import shutil
import sys
from pathlib import Path

DATASET_FILE = Path("data/processed/sequence_dataset.jsonl")
META_FILE = Path("data/processed/sequence_meta.json")
ARTIFACT_DIR = Path("artifacts/ml")
PLOTS_DIR = ARTIFACT_DIR / "plots"
# Candidate architectures trained and compared in this pipeline.
MODEL_TYPES = ("rnn", "lstm", "bilstm")


def _json_safe(value):
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, Path):
        return value.as_posix()
    if hasattr(value, "tolist"):
        return value.tolist()
    if hasattr(value, "item"):
        return value.item()
    return value


def _require(module_name: str):
    module = importlib.import_module(module_name)
    return module


def _save_training_curves(
    plt,
    histories: dict[str, dict[str, list[float]]],
    output_path: Path,
    keep_open: bool = False,
):
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    metrics_layout = [
        ("loss", "val_loss", "Loss"),
        ("accuracy", "val_accuracy", "Accuracy"),
    ]

    for ax, (train_key, val_key, title) in zip(axes, metrics_layout):
        for model_name, history in histories.items():
            train_values = history.get(train_key, [])
            val_values = history.get(val_key, [])
            if train_values:
                ax.plot(train_values, label=f"{model_name}-train")
            if val_values:
                ax.plot(val_values, linestyle="--", label=f"{model_name}-val")

        ax.set_title(title)
        ax.set_xlabel("Epoch")
        ax.grid(alpha=0.25)
        ax.legend(fontsize=8)

    model_caption = " vs ".join(name.upper() for name in histories.keys())
    fig.suptitle(f"Training Curves: {model_caption}")
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    if not keep_open:
        plt.close(fig)


def _save_model_comparison_plot(
    np,
    plt,
    metrics_out: dict[str, dict[str, float]],
    output_path: Path,
    keep_open: bool = False,
):
    model_names = list(metrics_out.keys())
    score_names = [
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
    ]
    x = np.arange(len(model_names))
    width = 0.18
    center_offset = (len(score_names) - 1) / 2

    fig, ax = plt.subplots(figsize=(10, 5))
    for idx, metric_name in enumerate(score_names):
        offsets = x + (idx - center_offset) * width
        values = [metrics_out[name][metric_name] for name in model_names]
        ax.bar(offsets, values, width=width, label=metric_name)

    ax.set_title("Model Comparison on Test Split")
    ax.set_ylabel("Score")
    ax.set_xticks(x)
    ax.set_xticklabels(model_names)
    ax.set_ylim(0.0, 1.0)
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    if not keep_open:
        plt.close(fig)


def _save_confusion_matrix_plot(
    np,
    plt,
    confusion_matrix,
    action_labels: list[str],
    model_name: str,
    output_path: Path,
    keep_open: bool = False,
):
    fig, ax = plt.subplots(figsize=(8, 7))
    cm = np.asarray(confusion_matrix)
    image = ax.imshow(cm, cmap="Blues")
    fig.colorbar(image, ax=ax, fraction=0.046, pad=0.04)

    ax.set_title(f"Confusion Matrix ({model_name})")
    ax.set_xlabel("Predicted")
    ax.set_ylabel("True")
    ax.set_xticks(range(len(action_labels)))
    ax.set_yticks(range(len(action_labels)))
    ax.set_xticklabels(action_labels, rotation=45, ha="right")
    ax.set_yticklabels(action_labels)

    threshold = cm.max() / 2.0 if cm.size else 0.0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            value = int(cm[i, j])
            color = "white" if value > threshold else "black"
            ax.text(j, i, str(value), ha="center", va="center", color=color, fontsize=8)

    fig.tight_layout()
    fig.savefig(output_path, dpi=180)
    if not keep_open:
        plt.close(fig)


def _build_textual_assessment(
    metrics_out: dict[str, dict[str, object]],
    best_name: str,
    action_labels: list[str],
) -> list[str]:
    ranked = sorted(
        metrics_out.items(),
        key=lambda item: (
            item[1]["f1_macro"],
            item[1]["accuracy"],
        ),
        reverse=True,
    )

    best_metrics = metrics_out[best_name]
    lines = [
        (
            "Best model is "
            f"{best_name} with f1_macro={best_metrics['f1_macro']:.4f} "
            f"and accuracy={best_metrics['accuracy']:.4f}."
        )
    ]

    if len(ranked) > 1:
        second_name, second_metrics = ranked[1]
        delta_f1 = best_metrics["f1_macro"] - second_metrics["f1_macro"]
        delta_acc = best_metrics["accuracy"] - second_metrics["accuracy"]
        lines.append(
            (
                f"Compared to {second_name}, the best model improves "
                f"f1_macro by {delta_f1:.4f} and accuracy by {delta_acc:.4f}."
            )
        )
    else:
        lines.append(
            "Only one model was trained, so this result is selected without cross-model comparison."
        )

    lines.append("Ranking by selection criteria:")
    for rank, (model_name, model_metrics) in enumerate(ranked, start=1):
        lines.append(
            (
                f"{rank}. {model_name}: "
                f"f1_macro={model_metrics['f1_macro']:.4f}, "
                f"accuracy={model_metrics['accuracy']:.4f}, "
                f"precision_macro={model_metrics['precision_macro']:.4f}, "
                f"recall_macro={model_metrics['recall_macro']:.4f}."
            )
        )

    macro_weighted_gap = abs(best_metrics["f1_weighted"] - best_metrics["f1_macro"])
    if macro_weighted_gap > 0.05:
        lines.append(
            (
                "Noticeable gap between f1_weighted and f1_macro suggests class "
                "imbalance effects; macro-F1 is prioritized for fair class coverage."
            )
        )
    else:
        lines.append(
            "f1_weighted and f1_macro are close, indicating balanced performance across classes."
        )

    lines.append(
        "Selection criterion: maximize f1_macro on test split, break ties using accuracy."
    )

    pred_distribution = best_metrics.get("pred_distribution", [])
    if isinstance(pred_distribution, list) and pred_distribution:
        total_pred = sum(int(v) for v in pred_distribution)
        max_count = max(int(v) for v in pred_distribution)
        dominant_idx = pred_distribution.index(max_count)
        dominant_ratio = (max_count / total_pred) if total_pred else 0.0
        if dominant_ratio >= 0.7:
            dominant_label = (
                action_labels[dominant_idx]
                if 0 <= dominant_idx < len(action_labels)
                else f"action_{dominant_idx}"
            )
            lines.append(
                (
                    "Warning: prediction collapse detected. "
                    f"Top predicted class '{dominant_label}' accounts for "
                    f"{dominant_ratio:.2%} of predictions."
                )
            )

    return lines


def _show_plots_if_requested(plt, enabled: bool):
    if not enabled:
        return
    try:
        plt.show()
    except Exception as ex:
        print(f"Unable to display plots interactively: {ex}")
    finally:
        plt.close("all")


def _compute_class_weights(np, y_train, num_actions: int) -> dict[int, float]:
    counts = np.bincount(y_train, minlength=num_actions).astype(np.float64)
    total = float(np.sum(counts))
    nonzero_classes = int(np.sum(counts > 0))
    if total <= 0 or nonzero_classes <= 0:
        return {}

    weights: dict[int, float] = {}
    for class_idx, class_count in enumerate(counts.tolist()):
        if class_count > 0:
            weights[int(class_idx)] = float(total / (nonzero_classes * class_count))
    return weights


def _oversample_minority_classes(np, x_train, y_train, seed: int):
    classes, counts = np.unique(y_train, return_counts=True)
    if len(classes) <= 1:
        return x_train, y_train

    rng = np.random.default_rng(seed)
    target_count = int(np.max(counts))
    sampled_indices = []

    for class_id, class_count in zip(classes, counts):
        class_indices = np.where(y_train == class_id)[0]
        sampled_indices.append(class_indices)

        deficit = int(target_count - class_count)
        if deficit > 0:
            extra = rng.choice(class_indices, size=deficit, replace=True)
            sampled_indices.append(extra)

    merged_indices = np.concatenate(sampled_indices)
    rng.shuffle(merged_indices)
    return x_train[merged_indices], y_train[merged_indices]


def load_dataset() -> tuple[list[list[int]], list[int], list[str]]:
    if not DATASET_FILE.exists():
        raise FileNotFoundError(
            f"Missing dataset file: {DATASET_FILE}. Run prepare_sequences.py first."
        )

    xs: list[list[int]] = []
    ys: list[int] = []
    splits: list[str] = []

    with DATASET_FILE.open("r", encoding="utf-8") as f:
        for line in f:
            obj = json.loads(line)
            xs.append(obj["x_actions"])
            ys.append(obj["y_action"])
            splits.append(obj["split"])

    return xs, ys, splits


def _compile_model(model):
    model.compile(
        optimizer="adam",
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def _build_base_model(tf, model_name: str, window_size: int, num_actions: int):
    layers = tf.keras.layers

    model = tf.keras.Sequential(name=model_name)
    model.add(layers.Input(shape=(window_size,)))
    model.add(layers.Embedding(input_dim=num_actions, output_dim=16))
    return model


def make_rnn_model(tf, window_size: int, num_actions: int):
    layers = tf.keras.layers
    model = _build_base_model(tf, "rnn", window_size, num_actions)
    model.add(layers.SimpleRNN(32))
    model.add(layers.Dropout(0.2))
    model.add(layers.Dense(num_actions, activation="softmax"))
    return _compile_model(model)


def make_lstm_model(tf, window_size: int, num_actions: int):
    layers = tf.keras.layers
    model = _build_base_model(tf, "lstm", window_size, num_actions)
    model.add(layers.LSTM(32))
    model.add(layers.Dropout(0.2))
    model.add(layers.Dense(num_actions, activation="softmax"))
    return _compile_model(model)


def make_bilstm_model(tf, window_size: int, num_actions: int):
    layers = tf.keras.layers
    model = _build_base_model(tf, "bilstm", window_size, num_actions)
    model.add(layers.Bidirectional(layers.LSTM(16)))
    model.add(layers.Dropout(0.2))
    model.add(layers.Dense(num_actions, activation="softmax"))
    return _compile_model(model)


MODEL_BUILDERS = {
    "rnn": make_rnn_model,
    "lstm": make_lstm_model,
    "bilstm": make_bilstm_model,
}


def resolve_model_types(raw_model_args: list[str] | None) -> tuple[str, ...]:
    if not raw_model_args:
        return MODEL_TYPES

    selected: list[str] = []
    for group in raw_model_args:
        for token in group.split(","):
            model_name = token.strip().lower()
            if not model_name:
                continue
            if model_name not in MODEL_BUILDERS:
                valid = ", ".join(MODEL_TYPES)
                raise ValueError(f"Unsupported model '{model_name}'. Use one of: {valid}")
            if model_name not in selected:
                selected.append(model_name)

    if not selected:
        valid = ", ".join(MODEL_TYPES)
        raise ValueError(f"No model selected. Use one of: {valid}")

    return tuple(selected)


def make_model(tf, model_type: str, window_size: int, num_actions: int):
    # Model architectures are split into dedicated builders for easier standalone runs.
    builder = MODEL_BUILDERS.get(model_type)
    if builder is None:
        valid = ", ".join(MODEL_TYPES)
        raise ValueError(f"Unsupported model type: {model_type}. Use one of: {valid}")
    return builder(tf, window_size, num_actions)


def train_and_eval(
    model_types: tuple[str, ...] = MODEL_TYPES,
    show_plots: bool = False,
    use_class_weight: bool = True,
    oversample_train: bool = False,
):
    if sys.version_info >= (3, 13):
        raise RuntimeError(
            "TensorFlow training is recommended on Python 3.11/3.12. "
            "Current interpreter is too new for many TF wheels."
        )

    np = _require("numpy")
    tf = _require("tensorflow")
    plt = _require("matplotlib.pyplot")
    sklearn_metrics = _require("sklearn.metrics")

    if not META_FILE.exists():
        raise FileNotFoundError(f"Missing metadata file: {META_FILE}")

    meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    window_size = int(meta["window_size"])
    num_actions = int(meta["num_actions"])
    action_labels = list(meta.get("actions", []))
    if len(action_labels) != num_actions:
        action_labels = [f"action_{idx}" for idx in range(num_actions)]

    xs, ys, splits = load_dataset()
    x = np.array(xs, dtype=np.int32)
    y = np.array(ys, dtype=np.int32)
    splits_arr = np.array(splits)

    x_train, y_train = x[splits_arr == "train"], y[splits_arr == "train"]
    x_val, y_val = x[splits_arr == "val"], y[splits_arr == "val"]
    x_test, y_test = x[splits_arr == "test"], y[splits_arr == "test"]

    if oversample_train:
        x_train, y_train = _oversample_minority_classes(np, x_train, y_train, seed=42)

    class_weight = _compute_class_weights(np, y_train, num_actions) if use_class_weight else None

    np.random.seed(42)
    tf.random.set_seed(42)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    PLOTS_DIR.mkdir(parents=True, exist_ok=True)

    metrics_out: dict[str, dict[str, object]] = {}
    histories_out: dict[str, dict[str, list[float]]] = {}
    best_name = None
    best_f1 = -1.0
    best_accuracy = -1.0
    best_payload = None

    for model_name in model_types:
        model = make_model(tf, model_name, window_size, num_actions)
        callbacks = [
            tf.keras.callbacks.EarlyStopping(
                monitor="val_loss", patience=3, restore_best_weights=True
            )
        ]

        history = model.fit(
            x_train,
            y_train,
            validation_data=(x_val, y_val),
            epochs=15,
            batch_size=64,
            verbose=0,
            callbacks=callbacks,
            class_weight=class_weight,
        )

        y_pred_prob = model.predict(x_test, verbose=0)
        y_pred = np.argmax(y_pred_prob, axis=1)

        acc = float(sklearn_metrics.accuracy_score(y_test, y_pred))
        precision_macro = float(
            sklearn_metrics.precision_score(
                y_test, y_pred, average="macro", zero_division=0
            )
        )
        recall_macro = float(
            sklearn_metrics.recall_score(y_test, y_pred, average="macro", zero_division=0)
        )
        f1_macro = float(sklearn_metrics.f1_score(y_test, y_pred, average="macro"))
        f1_weighted = float(
            sklearn_metrics.f1_score(y_test, y_pred, average="weighted", zero_division=0)
        )
        confusion_matrix = sklearn_metrics.confusion_matrix(
            y_test, y_pred, labels=list(range(num_actions))
        )
        pred_distribution = np.bincount(y_pred, minlength=num_actions).tolist()

        model.save(ARTIFACT_DIR / f"{model_name}.keras")
        histories_out[model_name] = {
            key: [float(v) for v in values]
            for key, values in history.history.items()
            if isinstance(values, list)
        }

        metrics_out[model_name] = {
            "accuracy": acc,
            "precision_macro": precision_macro,
            "recall_macro": recall_macro,
            "f1_macro": f1_macro,
            "f1_weighted": f1_weighted,
            "epochs_ran": len(history.history.get("loss", [])),
            "confusion_matrix": confusion_matrix.tolist(),
            "pred_distribution": pred_distribution,
        }

        # Best model is selected by macro-F1, then accuracy as tie-breaker.
        if f1_macro > best_f1 or (f1_macro == best_f1 and acc > best_accuracy):
            best_f1 = f1_macro
            best_accuracy = acc
            best_name = model_name
            best_payload = {
                "y_pred": y_pred,
                "y_pred_prob": y_pred_prob,
                "confusion_matrix": confusion_matrix,
            }

    if best_name is None or best_payload is None:
        raise RuntimeError("Training finished without selecting a best model.")

    best_model_file = ARTIFACT_DIR / f"{best_name}.keras"
    # Persist a stable best-model artifact for downstream services.
    shutil.copy2(best_model_file, ARTIFACT_DIR / "model_best.keras")

    classification_report_text = sklearn_metrics.classification_report(
        y_test,
        best_payload["y_pred"],
        labels=list(range(num_actions)),
        target_names=action_labels,
        digits=4,
        zero_division=0,
    )
    (ARTIFACT_DIR / "classification_report_best.txt").write_text(
        classification_report_text,
        encoding="utf-8",
    )

    prediction_rows = []
    for idx, (true_idx, pred_idx, prob_vector) in enumerate(
        zip(y_test.tolist(), best_payload["y_pred"].tolist(), best_payload["y_pred_prob"])
    ):
        prediction_rows.append(
            {
                "sample_index": idx,
                "true_id": int(true_idx),
                "pred_id": int(pred_idx),
                "true_label": action_labels[int(true_idx)],
                "pred_label": action_labels[int(pred_idx)],
                "confidence": float(np.max(prob_vector)),
            }
        )

    (ARTIFACT_DIR / "predictions_best.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in prediction_rows),
        encoding="utf-8",
    )

    training_curve_plot = PLOTS_DIR / "training_curves.png"
    comparison_plot = PLOTS_DIR / "model_comparison.png"
    confusion_plot = PLOTS_DIR / "confusion_matrix_best.png"

    _save_training_curves(
        plt,
        histories_out,
        training_curve_plot,
        keep_open=show_plots,
    )
    _save_model_comparison_plot(
        np,
        plt,
        metrics_out,
        comparison_plot,
        keep_open=show_plots,
    )
    _save_confusion_matrix_plot(
        np,
        plt,
        best_payload["confusion_matrix"],
        action_labels,
        best_name,
        confusion_plot,
        keep_open=show_plots,
    )
    _show_plots_if_requested(plt, show_plots)

    evaluation_text = _build_textual_assessment(
        {name: data for name, data in metrics_out.items()},
        best_name,
        action_labels,
    )
    (ARTIFACT_DIR / "evaluation_text.txt").write_text(
        "\n".join(evaluation_text),
        encoding="utf-8",
    )

    summary = {
        "metrics": metrics_out,
        "model_best": best_name,
        "selection_criteria": "highest f1_macro on test split, tie-break by accuracy",
        "artifacts": {
            "models": [str((ARTIFACT_DIR / f"{name}.keras").as_posix()) for name in model_types],
            "model_best": str((ARTIFACT_DIR / "model_best.keras").as_posix()),
            "classification_report_best": str(
                (ARTIFACT_DIR / "classification_report_best.txt").as_posix()
            ),
            "predictions_best": str((ARTIFACT_DIR / "predictions_best.jsonl").as_posix()),
            "plots": {
                "training_curves": str(training_curve_plot.as_posix()),
                "model_comparison": str(comparison_plot.as_posix()),
                "confusion_matrix_best": str(confusion_plot.as_posix()),
            },
            "evaluation_text": str((ARTIFACT_DIR / "evaluation_text.txt").as_posix()),
        },
        "evaluation_text": evaluation_text,
        "dataset": {
            "window_size": window_size,
            "num_actions": num_actions,
            "actions": action_labels,
            "test_samples": int(len(y_test)),
        },
        "training": {
            "class_weight_enabled": bool(use_class_weight),
            "oversample_train_enabled": bool(oversample_train),
            "class_weight": class_weight if class_weight is not None else {},
            "train_samples": int(len(y_train)),
        },
    }

    (ARTIFACT_DIR / "metrics_summary.json").write_text(
        json.dumps(_json_safe(summary), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(json.dumps(_json_safe(summary), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Train and evaluate sequence models (rnn, lstm, bilstm)."
    )
    parser.add_argument(
        "--models",
        nargs="+",
        help="Train only selected model(s), e.g. --models rnn or --models rnn,lstm",
    )
    parser.add_argument(
        "--show-plots",
        action="store_true",
        help="Display training/evaluation plots interactively after saving them.",
    )
    parser.add_argument(
        "--disable-class-weight",
        action="store_true",
        help="Disable class weighting for imbalanced-class mitigation.",
    )
    parser.add_argument(
        "--oversample-train",
        action="store_true",
        help="Oversample minority classes in the training split before fitting.",
    )

    try:
        args = parser.parse_args()
        selected_models = resolve_model_types(args.models)
        train_and_eval(
            selected_models,
            show_plots=args.show_plots,
            use_class_weight=not args.disable_class_weight,
            oversample_train=args.oversample_train,
        )
    except ValueError as ex:
        print(str(ex))
        raise
    except ModuleNotFoundError as ex:
        missing = str(ex).split("'")[1] if "'" in str(ex) else str(ex)
        print(
            "Missing dependency for ML training:",
            missing,
            "\nInstall package(s) then rerun this script.",
        )
        raise
