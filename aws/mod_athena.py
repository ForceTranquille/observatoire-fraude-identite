"""Étape AWS 3 : exécuter les requêtes Athena, puis relire leurs résultats en Python.

Comme dans le schéma « AWS – ETL de base » du cours :
1. Athena exécute chaque requête de athena_requetes.sql sur les tables Glue;
2. Athena écrit le résultat en CSV dans s3://observatoire-fraude-identite-output/athena/;
3. ce script relit le CSV depuis le bucket de sortie avec boto3, le charge dans
   un DataFrame pandas et le copie dans rapports/athena/.

    python aws/mod_athena.py
"""

from __future__ import annotations

import argparse
import io
import logging
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlparse

import boto3
import pandas as pd
from botocore.exceptions import BotoCoreError, ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du projet
from utils import mod_config as config  # noqa: E402

log = logging.getLogger("aws.athena")

FICHIER_SQL = Path(__file__).with_name("athena_requetes.sql")
DOSSIER_RESULTATS = config.RAPPORTS / "athena"


def requetes(texte: str) -> list[tuple[str, str]]:
    """Découpe le fichier SQL en (titre, requête), le titre étant le commentaire qui précède."""
    resultat, titre, lignes = [], "", []
    for ligne in texte.splitlines():
        if ligne.startswith("-- ") and not lignes:
            titre = ligne[3:].strip()
        elif ligne.strip():
            lignes.append(ligne)
        if ligne.rstrip().endswith(";"):
            resultat.append((titre, "\n".join(lignes).rstrip(";")))
            titre, lignes = "", []
    return resultat


def executer(athena, sql: str, sortie: str) -> str:
    """Lance la requête et retourne l'emplacement S3 du CSV de résultats."""
    qid = athena.start_query_execution(
        QueryString=sql, QueryExecutionContext={"Database": config.GLUE_DATABASE},
        ResultConfiguration={"OutputLocation": sortie})["QueryExecutionId"]
    while True:
        execution = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        etat = execution["Status"]
        if etat["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if etat["State"] != "SUCCEEDED":
        raise RuntimeError(etat.get("StateChangeReason", etat["State"]))
    return execution["ResultConfiguration"]["OutputLocation"]


def lire_resultat(s3, emplacement: str) -> pd.DataFrame:
    """Relit un CSV de résultats Athena (s3://bucket/cle.csv) dans un DataFrame."""
    url = urlparse(emplacement)
    objet = s3.get_object(Bucket=url.netloc, Key=url.path.lstrip("/"))
    return pd.read_csv(io.BytesIO(objet["Body"].read()))


def nom_fichier(numero: int, titre: str) -> str:
    """« 3. Pertes par catégorie » -> « 03_3_pertes_par_categorie.csv » (ASCII seulement)."""
    sans_accents = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode()
    court = re.sub(r"[^a-z0-9]+", "_", sans_accents.lower()).strip("_")[:50]
    return f"{numero:02d}_{court}.csv"


def executer_tout(bucket_output: str = config.S3_BUCKET_OUTPUT, region: str = config.AWS_REGION
                  ) -> list[tuple[str, pd.DataFrame | None]]:
    """Exécute chaque requête, relit son CSV et le copie dans rapports/athena/.
    Retourne (titre, résultat) pour chaque requête; None si elle a échoué."""
    athena = boto3.client("athena", region_name=region)
    s3 = boto3.client("s3", region_name=region)
    sortie = f"s3://{bucket_output}/athena/"
    DOSSIER_RESULTATS.mkdir(parents=True, exist_ok=True)
    resultats = []
    for numero, (titre, sql) in enumerate(requetes(FICHIER_SQL.read_text(encoding="utf-8")), start=1):
        log.info("Requête : %s", titre)
        try:
            emplacement = executer(athena, sql, sortie)
            resultat = lire_resultat(s3, emplacement)
        except (RuntimeError, ClientError, BotoCoreError, pd.errors.ParserError) as erreur:
            log.error("Échec : %s", erreur)
            resultats.append((titre, None))
            continue
        resultat.to_csv(DOSSIER_RESULTATS / nom_fichier(numero, titre), index=False)
        resultats.append((titre, resultat))
    return resultats


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket-output", default=config.S3_BUCKET_OUTPUT)
    p.add_argument("--region", default=config.AWS_REGION)
    args = p.parse_args()

    for titre, resultat in executer_tout(args.bucket_output, args.region):
        if resultat is not None:
            print(f"\n--- {titre}")
            print(resultat.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
