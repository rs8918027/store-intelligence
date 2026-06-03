FROM python:3.11-slim

WORKDIR /app

COPY requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt pydantic>=2.0

COPY app ./app
COPY pipeline/schema.py ./pipeline/schema.py
COPY pipeline/__init__.py ./pipeline/__init__.py
COPY config ./config
COPY data ./data
COPY scripts/seed_api.py ./scripts/seed_api.py

ENV PYTHONPATH=/app
ENV DATA_DIR=/app/data
ENV DATABASE_URL=/app/data/store.db

RUN python scripts/seed_api.py || true

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
