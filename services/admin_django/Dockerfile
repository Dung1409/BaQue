FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && pip install --no-cache-dir numpy==1.26.4 tensorflow==2.18.0

COPY services/admin_django /app

CMD ["sh", "-c", "python manage.py migrate; python manage.py createsuperuser --noinput || true; python manage.py runserver 0.0.0.0:8000"]
