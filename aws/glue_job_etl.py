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

# Mêmes règles que src/fraude/nettoyage.py, pour que les tables signalements
# (pandas) et signalements_glue (Glue) donnent les mêmes chiffres.
INCONNU = "Inconnu"
VALEURS_INCONNUES = ["", "Not Available", "Unknown", "Not Specified", "Other/unknown",
                     "Not Available / non disponible", "Prefer not to say", "Incomplete"]
PROVINCES_FR = {
    "Ontario": "Ontario", "Quebec": "Québec", "British Columbia": "Colombie-Britannique",
    "Alberta": "Alberta", "Manitoba": "Manitoba", "Saskatchewan": "Saskatchewan",
    "Nova Scotia": "Nouvelle-Écosse", "New Brunswick": "Nouveau-Brunswick",
    "Newfoundland And Labrador": "Terre-Neuve-et-Labrador",
    "Prince Edward Island": "Île-du-Prince-Édouard", "Yukon": "Yukon",
    "North West Territories": "Territoires du Nord-Ouest", "Nunavut": "Nunavut",
}
AGES = {"Not Available / non disponible": INCONNU, "Deceased / Décédé": "Décédé",
        "Business / Entreprise": "Entreprise", "100 +": "100+"}


def inconnus(colonne):
    """Valeur vide ou « non disponible » -> « Inconnu »."""
    valeur = F.trim(F.col(colonne))
    return F.when(valeur.isNull() | valeur.isin(VALEURS_INCONNUES), F.lit(INCONNU)).otherwise(valeur)


def province(colonne):
    """Province en français, « Inconnu » ou « Hors Canada », comme dans nettoyage.py."""
    valeur = F.trim(F.col(colonne))
    resultat = F.when(valeur.isNull() | valeur.isin(VALEURS_INCONNUES), F.lit(INCONNU))
    for anglais, francais in PROVINCES_FR.items():
        resultat = resultat.when(valeur == anglais, F.lit(francais))
    return resultat.otherwise(F.lit("Hors Canada"))



# --- Extraction ---
brut = (spark.read.option("header", True).option("encoding", "UTF-8")
        .option("quote", '"').option("escape", '"')
        .csv(f"s3://{bucket}/raw/cafc/"))

# --- Transformation ---
df = brut.select([F.col(f"`{source}`").alias(cible) for source, cible in COLONNES.items()])
for colonne in ("canal", "methode", "genre", "langue", "categorie", "type_plainte"):
    df = df.withColumn(colonne, inconnus(colonne))
df = (
    df.withColumn("identifiant", F.col("identifiant").cast("long"))
    .withColumn("date_recue", F.to_date("date_recue", "yyyy-MM-dd"))
    .withColumn("perte", F.regexp_replace("perte", "[$,]", "").cast("double"))
    .withColumn("nb_victimes", F.col("nb_victimes").cast("int"))
    .withColumn("tranche_age", F.trim(F.regexp_replace("tranche_age", "^'", "")))
    .replace(AGES, subset=["tranche_age"])
    .withColumn("tranche_age", F.regexp_replace("tranche_age", " - ", "-"))
    .withColumn("province", province("province"))
    .withColumn("atteinte_identite", F.col("categorie").isin(CATEGORIES_IDENTITE))
    .withColumn("est_victime", F.col("type_plainte") == "Victim")
    .withColumn("annee", F.year("date_recue"))
    .fillna({"perte": 0.0, "nb_victimes": 0})
    .withColumn("a_perte", F.col("perte") > 0)
    .dropDuplicates(["identifiant"])
    .dropna(subset=["identifiant", "date_recue"])
)

# --- Chargement ---
(df.write.mode("overwrite").partitionBy("annee")
   .parquet(f"s3://{bucket}/curated/signalements_glue/"))

job.commit()
