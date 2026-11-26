FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CARTLY_DB_PATH=/data/food_competitor.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN groupadd --system --gid 10001 cartly \
    && useradd --system --uid 10001 --gid cartly --home-dir /app cartly \
    && mkdir -p /data \
    && chown -R cartly:cartly /app /data

USER cartly
EXPOSE 8000

CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
