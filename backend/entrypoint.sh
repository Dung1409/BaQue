#!/bin/sh
set -e

echo "Waiting for MySQL to become available..."
attempt=0
until python -c "import os, pymysql; conn = pymysql.connect(host=os.getenv('MYSQL_HOST'), user=os.getenv('MYSQL_USER'), password=os.getenv('MYSQL_PASSWORD'), database=os.getenv('MYSQL_DATABASE'), port=int(os.getenv('MYSQL_PORT','3306')), charset='utf8mb4'); conn.close()" >/dev/null 2>&1; do
	attempt=$((attempt + 1))
	if [ "$attempt" -ge 30 ]; then
		echo "MySQL is not reachable after multiple attempts."
		exit 1
	fi
	sleep 2
done

echo "MySQL is available."

python manage.py makemigrations product_service ai_service --noinput
python manage.py migrate --noinput
python manage.py seed_categories
python manage.py collectstatic --noinput || true

exec gunicorn ai_ecom.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 120
