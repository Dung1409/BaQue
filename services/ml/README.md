# ML Training (Part A)

## Pipeline

1. Generate behavior data:

```bash
python services/data_pipeline/generate_user_behavior_data.py
```

2. Prepare sequence dataset:

```bash
python services/data_pipeline/prepare_sequences.py
```

3. Train and compare RNN/LSTM/BiLSTM:

```bash
python services/ml/train_sequence_models.py
```

Optional: train only selected model(s):

```bash
python services/ml/train_sequence_models.py --models rnn
python services/ml/train_sequence_models.py --models lstm
python services/ml/train_sequence_models.py --models bilstm
python services/ml/train_sequence_models.py --models rnn,lstm
```

Display plots after training:

```bash
python services/ml/train_sequence_models.py --show-plots
python services/ml/train_sequence_models.py --models bilstm --show-plots
```

Imbalanced-class mitigation options:

```bash
# default: class weighting enabled
python services/ml/train_sequence_models.py

# class weighting + oversampling (stronger anti-collapse setting)
python services/ml/train_sequence_models.py --oversample-train

# disable class weighting if you want to ablate its impact
python services/ml/train_sequence_models.py --disable-class-weight
```

Dedicated entrypoints per architecture:

```bash
python services/ml/train_rnn_model.py
python services/ml/train_lstm_model.py
python services/ml/train_bilstm_model.py
```

## Output

- `artifacts/ml/rnn.keras`
- `artifacts/ml/lstm.keras`
- `artifacts/ml/bilstm.keras`
- `artifacts/ml/model_best.keras`
- `artifacts/ml/metrics_summary.json`
- `artifacts/ml/classification_report_best.txt`
- `artifacts/ml/predictions_best.jsonl`
- `artifacts/ml/evaluation_text.txt`
- `artifacts/ml/plots/training_curves.png`
- `artifacts/ml/plots/model_comparison.png`
- `artifacts/ml/plots/confusion_matrix_best.png`

`metrics_summary.json` includes the selected `model_best` based on Macro-F1,
with accuracy as tie-breaker.
