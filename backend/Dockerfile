FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./alembic.ini
EXPOSE 10000
CMD ["sh","-c","case \"${DATABASE_URL:-}\" in postgresql+psycopg://*) ;; *) echo 'DATABASE_URL must use PostgreSQL with psycopg v3.' >&2; exit 1 ;; esac; exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-10000}\""]
