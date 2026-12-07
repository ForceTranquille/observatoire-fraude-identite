"""Étape AWS 2 : cataloguer les données avec un crawler Glue.

Crée la base Glue, un crawler sur curated/ et un déclencheur planifié
(chaque lundi à 12 h UTC, après la mise à jour hebdomadaire de GitHub Actions).
Le rôle IAM doit pouvoir lire le bucket (ex. CapstoneGlueRole dans le labo).

    python aws/glue_catalogue.py --bucket s3-c71-fraude-<nom> --role CapstoneGlueRole --lancer
"""

from __future__ import annotations

import argparse
import logging
import time

import boto3
from botocore.exceptions import ClientError

log = logging.getLogger("aws.glue")

BASE = "fraude_identite"
CRAWLER = "crawler-fraude-identite"
CRON = "cron(0 12 ? * MON *)"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket", required=True)
    p.add_argument("--role", required=True, help="nom ou ARN du rôle IAM du crawler")
    p.add_argument("--region", default="us-east-1")
    p.add_argument("--lancer", action="store_true", help="exécute le crawler tout de suite")
    args = p.parse_args()

    glue = boto3.client("glue", region_name=args.region)
    try:
        glue.create_database(DatabaseInput={"Name": BASE, "Description": "Fraude et vol d'identité (420-C71)"})
        log.info("Base Glue créée : %s", BASE)
    except glue.exceptions.AlreadyExistsException:
        log.info("Base Glue existante : %s", BASE)

    cibles = {"S3Targets": [{"Path": f"s3://{args.bucket}/curated/"}]}
    try:
        glue.create_crawler(Name=CRAWLER, Role=args.role, DatabaseName=BASE, Targets=cibles,
                            Schedule=CRON, TablePrefix="",
                            SchemaChangePolicy={"UpdateBehavior": "UPDATE_IN_DATABASE",
                                                "DeleteBehavior": "LOG"})
        log.info("Crawler créé : %s (planifié %s)", CRAWLER, CRON)
    except glue.exceptions.AlreadyExistsException:
        glue.update_crawler(Name=CRAWLER, Role=args.role, DatabaseName=BASE, Targets=cibles, Schedule=CRON)
        log.info("Crawler mis à jour : %s", CRAWLER)

    if args.lancer:
        try:
            glue.start_crawler(Name=CRAWLER)
        except ClientError as erreur:
            log.warning("Démarrage impossible : %s", erreur)
            return
        while (etat := glue.get_crawler(Name=CRAWLER)["Crawler"]["State"]) != "READY":
            log.info("Crawler : %s", etat)
            time.sleep(15)
        tables = glue.get_tables(DatabaseName=BASE)["TableList"]
        log.info("Tables cataloguées : %s", ", ".join(t["Name"] for t in tables))


if __name__ == "__main__":
    main()
