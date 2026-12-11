# Image commune à producer.py, consumer.py et à la préparation pour un modèle.
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONPATH=/app PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY modele ./modele
COPY io_d ./io_d
COPY utils ./utils
COPY streaming ./streaming
COPY donnees/echantillon ./donnees/echantillon
COPY donnees/reference ./donnees/reference

CMD ["python", "-m", "streaming.producer"]
