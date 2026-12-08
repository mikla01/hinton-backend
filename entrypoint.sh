#!/bin/sh
set -e

python - <<'PY'
import os, time, psycopg
for _ in range(30):
    try:
        with psycopg.connect(
            host=os.environ.get("POSTGRES_HOST", "hinton_postgres"),
            port=os.environ.get("POSTGRES_PORT", "5432"),
            dbname=os.environ.get("POSTGRES_DB", "hinton"),
            user=os.environ.get("POSTGRES_USER", "hinton"),
            password=os.environ.get("POSTGRES_PASSWORD", ""),
        ):
            break
    except Exception:
        time.sleep(1)
PY

python manage.py makemigrations accounts mail documents actions --noinput
python manage.py migrate --noinput
exec "$@"
