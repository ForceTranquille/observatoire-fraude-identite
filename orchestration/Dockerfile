# Image Airflow du projet : l'image officielle, plus les bibliothèques de la collecte.
# Construite depuis la racine du dépôt (docker compose --profile airflow build).
FROM apache/airflow:2.10.5-python3.11

COPY orchestration/requirements-airflow.txt /tmp/requirements-airflow.txt
RUN pip install --no-cache-dir -r /tmp/requirements-airflow.txt
