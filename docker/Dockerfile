# Image commune au producteur et au consommateur.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app/src PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY data/echantillon ./data/echantillon
COPY data/reference ./data/reference

CMD ["python", "-m", "fraude.streaming.producteur"]
