# AI Ecommerce Platform (Django + DRF + PyTorch + Neo4j + FAISS)

Production-oriented scaffold cho hệ thống thương mại điện tử có Product Service và AI Service.

## 1. Project Structure

```text
.
|-- backend/
|   |-- ai_ecom/
|   |   |-- settings.py
|   |   |-- urls.py
|   |   |-- celery.py
|   |-- product_service/
|   |   |-- models.py
|   |   |-- serializers.py
|   |   |-- views.py
|   |   |-- filters.py
|   |   |-- search.py
|   |   |-- management/commands/seed_categories.py
|   |-- ai_service/
|   |   |-- models.py
|   |   |-- views.py
|   |   |-- tasks.py
|   |   |-- lstm/
|   |   |-- graph/
|   |   |-- recommendation/
|   |   |-- rag/
|   |-- manage.py
|   |-- requirements.txt
|-- frontend/
|   |-- index.html
|   |-- styles.css
|   |-- app.js
|-- docker-compose.yml
|-- .env.example
```

## 2. Features

- Product service:
  - Models: Category, Product, ProductImage, Review, Inventory
  - CRUD product API
  - Filter theo category, gia, rating
  - Search theo tu khoa (compatible voi MySQL/SQLite)
- AI service:
  - User behavior collection: click, view, purchase
  - LSTM next-product prediction (PyTorch)
  - Hybrid recommendation: LSTM + knowledge graph + collaborative/content
  - Neo4j integration for graph nodes/relations
  - RAG pipeline with FAISS over product descriptions + reviews
  - Chat API co kha nang goi y san pham
- Ops:
  - Celery + Redis background jobs (train model, rebuild embeddings, sync graph)
  - Docker + Compose services: Django, MySQL, Redis, Neo4j, Celery, Frontend

## 3. API Endpoints

- `GET/POST /api/products/`
- `GET/PUT/PATCH/DELETE /api/products/{id}/`
- `GET /api/products/categories/`
- `GET/POST /api/products/{product_id}/reviews/`
- `GET/POST /api/user-behavior/`
- `POST /api/recommend/`
- `POST /api/chat/`

## 4. Local Run (without Docker)

### Backend

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-ai.txt  # optional: full LSTM/FAISS/embedding stack
copy ..\.env.example ..\.env
python manage.py makemigrations product_service ai_service
python manage.py migrate
python manage.py seed_categories
python manage.py seed_sample_products
python manage.py runserver
```

### Celery

```bash
cd backend
celery -A ai_ecom worker -l info
celery -A ai_ecom beat -l info
```

### Frontend

```bash
cd frontend
python -m http.server 5173
```

### Run tests locally (SQLite, no MySQL required)

```bash
cd backend
set DJANGO_DB_ENGINE=sqlite
set CELERY_TASK_ALWAYS_EAGER=True
python manage.py test
```

## 5. Docker Run

```bash
copy .env.example .env
docker compose up --build
```

Mac dinh Docker build se bo qua dependencies AI nang de khoi dong nhanh.
Neu can day du LSTM/FAISS/sentence-transformers trong container, set:

```bash
set INSTALL_AI_DEPS=true
docker compose up --build
```

Services:

- Backend: http://localhost:8000
- Frontend: http://localhost:5173
- Neo4j Browser: http://localhost:7474
- MySQL: localhost:3307

## 6. Example API Calls

### Create user behavior

```bash
curl -X POST http://localhost:8000/api/user-behavior/ \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "demo-user-1",
    "event_type": "view",
    "product": 1,
    "category": 1,
    "metadata": {"source": "homepage"},
    "occurred_at": "2026-04-16T12:00:00Z"
  }'
```

### Recommend

```bash
curl -X POST http://localhost:8000/api/recommend/ \
  -H "Content-Type: application/json" \
  -d '{"user_id":"demo-user-1","top_k":10}'
```

### Chat

```bash
curl -X POST http://localhost:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d '{"user_id":"demo-user-1","question":"Toi can laptop hoc AI duoi 30 trieu","top_k":5}'
```

## 7. Trigger Background Jobs

```bash
cd backend
python manage.py shell
```

```python
from ai_service.tasks import train_behavior_lstm, rebuild_embeddings, sync_catalog_to_graph
train_behavior_lstm.delay()
rebuild_embeddings.delay()
sync_catalog_to_graph.delay()
```

## 8. Notes

- Authentication JWT chua duoc bat theo scope hien tai.
- CI/CD chua duoc them theo yeu cau hien tai.
- Neu muon dung OpenAI, set `OPENAI_API_KEY` trong `.env`.

## 9. Troubleshooting

- Docker compose khong chay duoc voi loi ket noi docker engine:
  - Dam bao Docker Desktop dang running truoc khi goi `docker compose up --build`.
- Chay lenh Django local bi loi driver database tren Python moi:
  - Khuyen nghi dung Python 3.11 cho backend local de tuong thich day du voi stack phu thuoc.
