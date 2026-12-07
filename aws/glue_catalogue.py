"""Étape AWS 2 : cataloguer les données avec Glue (parties 1 et 3 du labo Glue).

Crée :
- la base c71_glue_db;
- le crawler c71-s3-crawler sur s3://observatoire-fraude-identite-input/curated/;
- le workflow c71-glue-workflow avec un déclencheur planifié (cron) qui lance
  le crawler chaque lundi à 12 h UTC.

Le rôle IAM est celui du labo (CapstoneGlueRole), qui doit pouvoir lire le bucket.

    python aws/glue_catalogue.py --lancer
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

log = logging.getLogger("aws.glue")

CRON = "cron(0 12 ? * MON *)"
POLITIQUE = {"UpdateBehavior": "UPDATE_IN_DATABASE", "DeleteBehavior": "LOG"}


def creer_base(glue) -> None:
    try:
        glue.create_database(DatabaseInput={"Name": config.GLUE_DATABASE,
                                            "Description": "Fraude et vol d'identité (420-C71)"})
        log.info("Base Glue créée : %s", config.GLUE_DATABASE)
    except glue.exceptions.AlreadyExistsException:
        log.info("Base Glue existante : %s", config.GLUE_DATABASE)


def creer_crawler(glue, bucket: str, role: str) -> None:
    cibles = {"S3Targets": [{"Path": f"s3://{bucket}/curated/"}]}
    try:
        glue.create_crawler(Name=config.GLUE_CRAWLER, Role=role, DatabaseName=config.GLUE_DATABASE,
                            Targets=cibles, SchemaChangePolicy=POLITIQUE)
        log.info("Crawler créé (à la demande) : %s", config.GLUE_CRAWLER)
    except glue.exceptions.AlreadyExistsException:
        glue.update_crawler(Name=config.GLUE_CRAWLER, Role=role, DatabaseName=config.GLUE_DATABASE,
                            Targets=cibles, SchemaChangePolicy=POLITIQUE)
        log.info("Crawler mis à jour : %s", config.GLUE_CRAWLER)


def creer_workflow(glue) -> None:
    """Workflow + déclencheur planifié qui lance le crawler (partie 3 du labo)."""
    try:
        glue.create_workflow(Name=config.GLUE_WORKFLOW, Description="Recatalogue les données chaque semaine")
        log.info("Workflow créé : %s", config.GLUE_WORKFLOW)
    except glue.exceptions.AlreadyExistsException:
        log.info("Workflow existant : %s", config.GLUE_WORKFLOW)
    try:
        glue.create_trigger(Name=config.GLUE_TRIGGER, WorkflowName=config.GLUE_WORKFLOW, Type="SCHEDULED",
                            Schedule=CRON, StartOnCreation=True,
                            Actions=[{"CrawlerName": config.GLUE_CRAWLER}])
        log.info("Déclencheur créé : %s (%s)", config.GLUE_TRIGGER, CRON)
    except glue.exceptions.AlreadyExistsException:
        log.info("Déclencheur existant : %s", config.GLUE_TRIGGER)


def lancer_crawler(glue) -> None:
    glue.start_crawler(Name=config.GLUE_CRAWLER)
    # On attend d'abord que le crawler démarre, puis qu'il revienne à READY.
    for _ in range(40):
        if glue.get_crawler(Name=config.GLUE_CRAWLER)["Crawler"]["State"] != "READY":
            break
        time.sleep(3)
    while (etat := glue.get_crawler(Name=config.GLUE_CRAWLER)["Crawler"]["State"]) != "READY":
        log.info("Crawler : %s", etat)
        time.sleep(15)
    dernier = glue.get_crawler(Name=config.GLUE_CRAWLER)["Crawler"].get("LastCrawl", {})
    log.info("Dernière exécution : %s", dernier.get("Status"))
    tables = glue.get_tables(DatabaseName=config.GLUE_DATABASE)["TableList"]
    log.info("Tables cataloguées : %s", ", ".join(t["Name"] for t in tables))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket-input", default=config.S3_BUCKET_INPUT)
    p.add_argument("--role", default=config.GLUE_ROLE, help="nom ou ARN du rôle IAM du crawler")
    p.add_argument("--region", default=config.AWS_REGION)
    p.add_argument("--lancer", action="store_true", help="exécute le crawler tout de suite")
    args = p.parse_args()

    glue = boto3.client("glue", region_name=args.region)
    creer_base(glue)
    creer_crawler(glue, args.bucket_input, args.role)
    creer_workflow(glue)
    if args.lancer:
        lancer_crawler(glue)


if __name__ == "__main__":
    main()
