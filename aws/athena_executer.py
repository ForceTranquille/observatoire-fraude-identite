"""Étape AWS 3 : exécuter les requêtes Athena de athena_requetes.sql.

Les résultats sont écrits dans s3://observatoire-fraude-identite-output/athena/,
comme le bucket de sortie du schéma vu en cours, et un résumé est affiché.

    python aws/athena_executer.py
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fraude import config  # noqa: E402

log = logging.getLogger("aws.athena")

FICHIER_SQL = Path(__file__).with_name("athena_requetes.sql")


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


def executer(athena, sql: str, sortie: str) -> list[list[str]]:
    qid = athena.start_query_execution(
        QueryString=sql, QueryExecutionContext={"Database": config.GLUE_DATABASE},
        ResultConfiguration={"OutputLocation": sortie})["QueryExecutionId"]
    while True:
        etat = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if etat["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if etat["State"] != "SUCCEEDED":
        raise RuntimeError(etat.get("StateChangeReason", etat["State"]))
    lignes = athena.get_query_results(QueryExecutionId=qid, MaxResults=20)["ResultSet"]["Rows"]
    return [[c.get("VarCharValue", "") for c in r["Data"]] for r in lignes]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket-output", default=config.S3_BUCKET_OUTPUT)
    p.add_argument("--region", default=config.AWS_REGION)
    args = p.parse_args()

    athena = boto3.client("athena", region_name=args.region)
    sortie = f"s3://{args.bucket_output}/athena/"
    for titre, sql in requetes(FICHIER_SQL.read_text(encoding="utf-8")):
        log.info("Requête : %s", titre)
        try:
            for ligne in executer(athena, sql, sortie)[:11]:
                print("   " + " | ".join(ligne))
        except RuntimeError as erreur:
            log.error("Échec : %s", erreur)


if __name__ == "__main__":
    main()
