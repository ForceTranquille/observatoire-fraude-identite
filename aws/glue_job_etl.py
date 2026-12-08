"""Script du job Glue c71-etl-job : l'ETL de base vu en cours (7 décembre).

Ce fichier ne s'exécute pas sur ma machine : glue_catalogue.py le dépose dans
s3://observatoire-fraude-identite-input/scripts/ et Glue le lance avec le
rôle du labo (son ARN).

    Extraction      : le CSV brut du Centre antifraude, dans raw/cafc/
    Transformation  : colonnes utiles renommées en français, montants et âges nettoyés,
                      indicateur « atteinte à l'identité » ajouté
    Chargement      : Parquet partitionné par année dans curated/signalements_glue/,
                      que le crawler transforme ensuite en table pour Athena
"""

import sys

from awsglue.context import GlueContext
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from pyspark.sql import functions as F

args = getResolvedOptions(sys.argv, ["JOB_NAME", "BUCKET_INPUT"])
bucket = args["BUCKET_INPUT"]

contexte = GlueContext(SparkContext.getOrCreate())
spark = contexte.spark_session
job = Job(contexte)
job.init(args["JOB_NAME"], args)

COLONNES = {
    "Numéro d'identification / Number ID": "identifiant",
    "Date Received / Date reçue": "date_recue",
    "Complaint Received Type": "canal",
    "Province/State": "province",
    "Fraud and Cybercrime Thematic Categories": "categorie",
    "Solicitation Method": "methode",
    "Gender": "genre",
    "Language of Correspondence": "langue",
    "Victim Age Range / Tranche d'âge des victimes": "tranche_age",
    "Complaint Type": "type_plainte",
    "Number of Victims / Nombre de victimes": "nb_victimes",
    "Dollar Loss /pertes financières": "perte",
}
CATEGORIES_IDENTITE = ["Identity Fraud", "Personal Info", "Phishing", "Spear Phishing"]

# --- Extraction ---
brut = spark.read.option("header", True).option("encoding", "UTF-8").csv(f"s3://{bucket}/raw/cafc/")

# --- Transformation ---
df = brut.select([F.col(f"`{source}`").alias(cible) for source, cible in COLONNES.items()])
df = (
    df.withColumn("identifiant", F.col("identifiant").cast("long"))
    .withColumn("date_recue", F.to_date("date_recue", "yyyy-MM-dd"))
    .withColumn("perte", F.regexp_replace("perte", "[$,]", "").cast("double"))
    .withColumn("nb_victimes", F.col("nb_victimes").cast("int"))
    .withColumn("tranche_age", F.regexp_replace(F.regexp_replace("tranche_age", "^'", ""), " - ", "-"))
    .withColumn("atteinte_identite", F.col("categorie").isin(CATEGORIES_IDENTITE))
    .withColumn("est_victime", F.col("type_plainte") == "Victim")
    .withColumn("annee", F.year("date_recue"))
    .fillna({"perte": 0.0, "nb_victimes": 0})
    .dropna(subset=["identifiant", "date_recue"])
    .dropDuplicates(["identifiant"])
)

# --- Chargement ---
(df.write.mode("overwrite").partitionBy("annee")
   .parquet(f"s3://{bucket}/curated/signalements_glue/"))

job.commit()
