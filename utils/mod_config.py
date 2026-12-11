"""Paramètres communs du projet : sources, chemins et constantes."""

import os
from pathlib import Path

VERSION = "1.1.0"

RACINE = Path(__file__).resolve().parents[1]
DONNEES = RACINE / "donnees"
BRUT = DONNEES / "raw"          # copies brutes : CSV, JSON et HTML tels que reçus
TRAITE = DONNEES / "processed"  # DataFrames nettoyés, en Parquet
FLUX = DONNEES / "flux"         # lots JSON Lines écrits par le consumer Kafka
REFERENCE = DONNEES / "reference"
ECHANTILLON = DONNEES / "echantillon"
RAPPORTS = RACINE / "rapports"
FIGURES = RACINE / "docs" / "figures"

# On s'identifie clairement auprès des serveurs qu'on interroge.
USER_AGENT = "observatoire-fraude-identite/1.0 (projet etudiant 420-C71-BB, BdeB)"
DELAI_ENTRE_REQUETES = 2.0  # secondes, par politesse envers les sites

# --- Source 1 : fichier du Centre antifraude du Canada (portail ouvert) ---
# On passe par l'API CKAN du portail pour trouver l'URL du CSV le plus récent,
# au lieu de coder en dur un nom de fichier qui change à chaque trimestre.
CKAN_PACKAGE_SHOW = "https://open.canada.ca/data/api/action/package_show"
CAFC_DATASET_ID = "6a09c998-cddb-4a22-beff-4dca67ab892f"

# --- Source 2 : API Web Data Service de Statistique Canada ---
STATCAN_WDS = "https://www150.statcan.gc.ca/t1/wds/rest"
STATCAN_TABLE = 35100177  # Statistiques des crimes fondés sur l'affaire
STATCAN_INFRACTIONS = {223: "Vol d'identité", 224: "Fraude à l'identité"}
STATCAN_STATISTIQUES = {1: "nombre_affaires", 2: "taux_100k"}
# Identifiants des membres de la dimension Géographie, vérifiés avec
# getCubeMetadata. La collecte revérifie les noms à chaque exécution.
STATCAN_GEOS = {
    1: "Canada",
    9: "Québec",
    14: "Montréal",
    11: "Québec (RMR)",
    12: "Sherbrooke",
    13: "Trois-Rivières",
    10: "Saguenay",
    2: "Terre-Neuve-et-Labrador",
    4: "Île-du-Prince-Édouard",
    5: "Nouvelle-Écosse",
    7: "Nouveau-Brunswick",
}
# Début du nom officiel attendu pour chaque membre (en français).
STATCAN_NOMS_ATTENDUS = {
    1: "Canada", 9: "Québec [24]", 14: "Montréal", 11: "Québec, Québec", 12: "Sherbrooke",
    13: "Trois-Rivières", 10: "Saguenay", 2: "Terre-Neuve", 4: "Île-du-Prince", 5: "Nouvelle-Écosse",
    7: "Nouveau-Brunswick",
}

# --- Source 3 : catalogue public des fuites de données (Have I Been Pwned) ---
# Ce point d'accès ne demande pas de clé et ne contient aucune adresse courriel :
# seulement la date, la taille et les types de données exposées par fuite.
HIBP_BREACHES = "https://haveibeenpwned.com/api/v3/breaches"
HIBP_DERNIERE = "https://haveibeenpwned.com/api/v3/latestbreach"

# --- Source 4 : pages publiques du Centre antifraude (scraping) ---
CAFC_SITE = "https://antifraudcentre-centreantifraude.ca"
CAFC_PAGE_AZ = CAFC_SITE + "/scams-fraudes/azindex-fra.htm"
CAFC_PAGE_NOUVELLES = CAFC_SITE + "/scams-fraudes/fraud-features-rubrique-fraude-fra.htm"

# --- Source 5 : fichier JSON, population par province (Statistique Canada) ---
# Tableau 17-10-0009-01, Estimations de la population, trimestrielles. Le fichier JSON est
# versionné dans donnees/reference, avec le numéro de vecteur de chaque province;
# « python -m io_d.mod_json --actualiser » le refait à partir de l'API de Statistique Canada.
POPULATION_JSON = REFERENCE / "population_provinces.json"

# --- Source 6 : base relationnelle PostgreSQL (transactions par carte de crédit) ---
# Le jeu « Credit Card Fraud Detection » (ULB, licence ODbL) : 284 807 transactions de
# septembre 2013, dont 492 frauduleuses. Il joue le rôle du système transactionnel d'une
# banque, qu'on interroge en SQL. Le fichier complet ne va pas dans Git (150 Mo) :
# on le copie dans donnees/raw/, sinon on charge l'échantillon du dépôt.
POSTGRES_DSN = os.environ.get("POSTGRES_DSN",
                              "postgresql://observatoire:observatoire@127.0.0.1:5433/fraude")
TRANSACTIONS_CSV = BRUT / "creditcard.csv"

# --- Source 7 : base NoSQL MongoDB (le catalogue des fuites, en documents) ---
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017")
MONGO_BASE = "observatoire"
MONGO_COLLECTION = "fuites"

# Catégories du Centre antifraude qu'on regroupe sous « atteinte à l'identité » :
# usage frauduleux d'une identité, vol de renseignements personnels et
# hameçonnage (le moyen le plus courant pour les obtenir).
CATEGORIES_IDENTITE = {"Identity Fraud", "Personal Info", "Phishing", "Spear Phishing"}

PROVINCES_CANADA = {
    "Ontario", "Quebec", "British Columbia", "Alberta", "Manitoba", "Saskatchewan",
    "Nova Scotia", "New Brunswick", "Newfoundland And Labrador",
    "Prince Edward Island", "Yukon", "North West Territories", "Nunavut",
}

# Kafka
# 127.0.0.1 plutôt que localhost : sous Windows, « localhost » peut d'abord viser
# l'adresse IPv6 ::1, alors que Docker ne publie le port de Kafka que sur 127.0.0.1.
KAFKA_BOOTSTRAP = "127.0.0.1:9092"
TOPIC_SIGNALEMENTS = "fraude.signalements"
TOPIC_FUITES = "fraude.fuites"
TOPIC_ALERTES = "fraude.alertes"

# AWS : mêmes conventions que les laboratoires du cours
# (bucket d'entrée et bucket de sortie, base et crawler Glue, rôle du labo).
S3_BUCKET_INPUT = "observatoire-fraude-identite-input"
S3_BUCKET_OUTPUT = "observatoire-fraude-identite-output"
GLUE_DATABASE = "c71_glue_db"
GLUE_CRAWLER = "c71-s3-crawler"
GLUE_WORKFLOW = "c71-glue-workflow"
GLUE_TRIGGER = "c71-glue-trigger"
GLUE_TRIGGER_CRAWLER = "c71-crawler-trigger"
GLUE_JOB = "c71-etl-job"
GLUE_ROLE = "CapstoneGlueRole"
AWS_REGION = "us-east-1"


def preparer_dossiers() -> None:
    """Crée les dossiers de données et de rapports s'ils n'existent pas."""
    for dossier in (BRUT, TRAITE, RAPPORTS, FIGURES):
        dossier.mkdir(parents=True, exist_ok=True)
