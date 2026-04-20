# aiservice2

Microservice skeleton for an e-commerce assistant system with:

- Data generation pipeline (`data_user500.csv` with 500 users, 8 actions)
- FastAPI services (`auth`, `catalog`, `chat_rag`)
- Neo4j service for knowledge graph ingestion

## Quick start

1. Copy `.env.example` to `.env` and adjust if needed.
2. Build and run services:

```bash
docker compose up --build
```

3. Service URLs:

- Frontend: `http://localhost:3000`
- Django Admin service: `http://localhost:8000`
- Django admin UI: `http://localhost:8000/admin`
- Django search API: `http://localhost:8000/search`
- Django cart API: `http://localhost:8000/cart/items`, `http://localhost:8000/cart/{user_id}`
- Django recommend API: `http://localhost:8000/recommend`
- Django chat API: `http://localhost:8000/chat`
- Django AI analytics API: `http://localhost:8000/ai/analytics`
- API Gateway: `http://localhost:8080/docs`
- Auth: `http://localhost:8001/docs`
- Catalog: `http://localhost:8002/docs`
- Chat RAG: `http://localhost:8003/docs`
- Neo4j Browser: `http://localhost:7474`

Seed products into Django ORM after stack is up:

```bash
curl -X POST http://localhost:8000/api/seed-products
```

Note: Django DB is persisted at `data/admin.sqlite3` via container mount, so you normally seed once.

Default local admin credentials:

- Username: `admin`
- Password: `admin12345`

Gateway example calls:

```bash
curl "http://localhost:8080/api/products/search?q=laptop"
curl -X POST http://localhost:8080/api/cart/items -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"product_id\":\"P0001\",\"quantity\":1}"
curl -X POST http://localhost:8080/api/cart/items/remove -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"product_id\":\"P0001\",\"quantity\":1}"
curl "http://localhost:8080/api/cart/U0001"
curl -X POST http://localhost:8080/api/recommend -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"recent_actions\":[\"view\",\"click\",\"add_to_cart\"],\"query\":\"tai nghe\"}"
curl -X POST http://localhost:8080/api/chat/messages -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"message\":\"gợi ý tai nghe\"}"
curl "http://localhost:8080/api/ai/analytics"
```

Django-centric API example calls:

```bash
curl "http://localhost:8000/search?q=laptop&limit=5"
curl -X POST http://localhost:8000/cart/items -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"product_id\":\"P0001\",\"quantity\":1}"
curl -X POST http://localhost:8000/cart/items/remove -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"product_id\":\"P0001\",\"quantity\":1}"
curl "http://localhost:8000/cart/U0001"
curl -X POST http://localhost:8000/recommend -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"recent_actions\":[\"view\",\"click\",\"add_to_cart\"],\"query\":\"tai nghe\",\"limit\":3}"
curl -X POST http://localhost:8000/chat -H "Content-Type: application/json" -d "{\"user_id\":\"U0001\",\"message\":\"so sanh 2 tai nghe\",\"context_product_ids\":[\"P0001\",\"P0002\"]}"
curl "http://localhost:8000/ai/analytics"
```

## Generate behavior data

Run locally:

```bash
python services/data_pipeline/generate_user_behavior_data.py
```

Or run bootstrap script on Windows PowerShell:

```powershell
./scripts/bootstrap_local.ps1
```

Output file:

- `data/raw/data_user500.csv`

## Prepare sequence dataset for RNN/LSTM/BiLSTM

```bash
python services/data_pipeline/prepare_sequences.py
```

Output files:

- `data/processed/sequence_dataset.jsonl`
- `data/processed/sequence_meta.json`

## Train RNN, LSTM, biLSTM

Recommended Python version for this step: `3.11` or `3.12`.

Install ML dependencies:

```bash
pip install -r requirements-ml.txt
```

```bash
python services/ml/train_sequence_models.py
```

Train only selected model(s):

```bash
python services/ml/train_sequence_models.py --models rnn
python services/ml/train_sequence_models.py --models lstm
python services/ml/train_sequence_models.py --models bilstm
python services/ml/train_sequence_models.py --models rnn,lstm
```

Show visualization windows while training/evaluating:

```bash
python services/ml/train_sequence_models.py --show-plots
python services/ml/train_sequence_models.py --models lstm --show-plots
```

Imbalance handling options:

```bash
# default: class-weight enabled
python services/ml/train_sequence_models.py

# stronger anti-collapse setup
python services/ml/train_sequence_models.py --oversample-train

# run without class-weight (for comparison)
python services/ml/train_sequence_models.py --disable-class-weight
```

Dedicated scripts for each architecture:

```bash
python services/ml/train_rnn_model.py
python services/ml/train_lstm_model.py
python services/ml/train_bilstm_model.py
```

Outputs:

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

## Ingest to Neo4j

After data generation and Neo4j startup:

```bash
python services/ingestion/ingest_to_neo4j.py
```

Graph entities and relations created:

- Nodes: `User`, `Product`, `Category`, `ActionType`
- Relations: `INTERACTED_WITH`, `PERFORMED`, `BELONGS_TO`, `NEXT_ACTION`

## GraphRAG chat behavior

- `chat_rag` will query Neo4j first when available.
- If Neo4j is unavailable, it falls back to local CSV retrieval.
- Response payload includes `source` (`neo4j_graph` or `csv_fallback`).

Health check:

```bash
curl http://localhost:8003/health
```

You should see `neo4j_connected: true` when graph is reachable.

## Frontend AI behavior

- Frontend now auto-calls recommendation API on search, add-to-cart, and chat interactions.
- Cart actions are persisted in Django and logged as behavior events for AI analytics.
- Right panel includes an AI Analytics card showing model status, behavior event count, and chat source distribution.

## Current scope in this first implementation wave

- Working API skeletons for auth/catalog/chat
- Deterministic data generation for 500 users
- Neo4j ingestion script with basic graph constraints

Next waves will add model training (RNN/LSTM/BiLSTM), model selection, and full GraphRAG orchestration.
