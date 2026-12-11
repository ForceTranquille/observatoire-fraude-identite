"""Étape AWS 2 : l'ETL de base avec Glue (schéma du cours du 7 décembre et labo Glue).

Crée :
- la base c71_glue_db;
- le job c71-etl-job, qui exécute scripts/glue_job_etl.py avec l'ARN du rôle :
  il lit le CSV brut dans raw/cafc/ et écrit curated/signalements_glue/;
- le crawler c71-s3-crawler sur curated/, qui transforme les Parquet en tables;
- le workflow c71-glue-workflow : un déclencheur planifié lance le job chaque
  lundi à 12 h UTC, puis un déclencheur conditionnel lance le crawler quand
  le job a réussi.

Le rôle IAM est celui du labo (CapstoneGlueRole). Il doit pouvoir lire et
écrire dans le bucket d'entrée.

    python aws/mod_s3.py                  # dépose les données et le script
    python aws/mod_glue.py --lancer     # crée tout, lance le job puis le crawler
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import BotoCoreError, ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du projet
from utils import mod_config as config  # noqa: E402

log = logging.getLogger("aws.glue")

CRON = "cron(0 12 ? * MON *)"
POLITIQUE = {"UpdateBehavior": "UPDATE_IN_DATABASE", "DeleteBehavior": "LOG"}


def arn_du_role(role: str, region: str) -> str:
    """Retourne l'ARN du rôle. Si IAM est bloqué (compte du labo), on garde le nom, que Glue accepte aussi."""
    if role.startswith("arn:"):
        return role
    try:
        return boto3.client("iam", region_name=region).get_role(RoleName=role)["Role"]["Arn"]
    except (ClientError, BotoCoreError) as erreur:
        log.warning("ARN du rôle introuvable (%s) : on utilise le nom %s", erreur, role)
        return role


def creer_base(glue) -> None:
    """Crée la base c71_glue_db si elle n'existe pas."""
    try:
        glue.create_database(DatabaseInput={"Name": config.GLUE_DATABASE,
                                            "Description": "Fraude et vol d'identité (420-C71)"})
        log.info("Base Glue créée : %s", config.GLUE_DATABASE)
    except glue.exceptions.AlreadyExistsException:
        log.info("Base Glue existante : %s", config.GLUE_DATABASE)


def creer_job(glue, bucket: str, role: str) -> None:
    """Crée ou met à jour le job c71-etl-job (Glue 4.0, PySpark)."""
    definition = dict(
        Description="ETL de base : CSV brut -> Parquet",
        Role=role,
        Command={"Name": "glueetl", "ScriptLocation": f"s3://{bucket}/scripts/glue_job_etl.py",
                 "PythonVersion": "3"},
        DefaultArguments={"--BUCKET_INPUT": bucket, "--job-language": "python"},
        GlueVersion="4.0", WorkerType="G.1X", NumberOfWorkers=2, Timeout=30,
    )
    try:
        glue.create_job(Name=config.GLUE_JOB, **definition)
        log.info("Job créé : %s", config.GLUE_JOB)
    except glue.exceptions.AlreadyExistsException:
        glue.update_job(JobName=config.GLUE_JOB, JobUpdate=definition)
        log.info("Job mis à jour : %s", config.GLUE_JOB)


def creer_crawler(glue, bucket: str, role: str) -> None:
    # Une cible par dossier : le crawler crée une table par dossier, même si deux
    # tables (signalements et signalements_glue) ont presque le même schéma.
    """Crée ou met à jour le crawler c71-s3-crawler, une cible par table de curated/."""
    dossiers = ["signalements", "signalements_glue", "fuites", "police_identite", "fiches_fraudes", "nouvelles_cafc",
                "jeu_tabulaire"]
    cibles = {"S3Targets": [{"Path": f"s3://{bucket}/curated/{nom}/"} for nom in dossiers]}
    try:
        glue.create_crawler(Name=config.GLUE_CRAWLER, Role=role, DatabaseName=config.GLUE_DATABASE,
                            Targets=cibles, SchemaChangePolicy=POLITIQUE)
        log.info("Crawler créé (à la demande) : %s", config.GLUE_CRAWLER)
    except glue.exceptions.AlreadyExistsException:
        glue.update_crawler(Name=config.GLUE_CRAWLER, Role=role, DatabaseName=config.GLUE_DATABASE,
                            Targets=cibles, SchemaChangePolicy=POLITIQUE)
        log.info("Crawler mis à jour : %s", config.GLUE_CRAWLER)


def creer_workflow(glue) -> None:
    """Partie 3 du labo : job planifié, puis crawler quand le job a réussi."""
    try:
        glue.create_workflow(Name=config.GLUE_WORKFLOW, Description="ETL hebdomadaire puis catalogue")
        log.info("Workflow créé : %s", config.GLUE_WORKFLOW)
    except glue.exceptions.AlreadyExistsException:
        log.info("Workflow existant : %s", config.GLUE_WORKFLOW)
    declencheurs = [
        dict(Name=config.GLUE_TRIGGER, Type="SCHEDULED", Schedule=CRON,
             Actions=[{"JobName": config.GLUE_JOB}]),
        dict(Name=config.GLUE_TRIGGER_CRAWLER, Type="CONDITIONAL",
             Predicate={"Logical": "ANY", "Conditions": [{"LogicalOperator": "EQUALS", "JobName": config.GLUE_JOB,
                                        "State": "SUCCEEDED"}]},
             Actions=[{"CrawlerName": config.GLUE_CRAWLER}]),
    ]
    for declencheur in declencheurs:
        try:
            glue.create_trigger(WorkflowName=config.GLUE_WORKFLOW, StartOnCreation=True, **declencheur)
            log.info("Déclencheur créé : %s", declencheur["Name"])
        except glue.exceptions.AlreadyExistsException:
            # Une version précédente a pu créer ce déclencheur avec une autre action
            # (le crawler au lieu du job) : on remet la bonne définition.
            mise_a_jour = {k: v for k, v in declencheur.items() if k in ("Schedule", "Predicate", "Actions")}
            glue.update_trigger(Name=declencheur["Name"], TriggerUpdate=mise_a_jour)
            log.info("Déclencheur mis à jour : %s", declencheur["Name"])


def lancer_job(glue) -> None:
    """Lance le job et attend la fin en affichant son état."""
    execution = glue.start_job_run(JobName=config.GLUE_JOB)["JobRunId"]
    while True:
        etat = glue.get_job_run(JobName=config.GLUE_JOB, RunId=execution)["JobRun"]
        if etat["JobRunState"] in ("SUCCEEDED", "FAILED", "STOPPED", "TIMEOUT", "ERROR"):
            break
        log.info("Job : %s", etat["JobRunState"])
        time.sleep(20)
    if etat["JobRunState"] != "SUCCEEDED":
        raise RuntimeError(f"Job {config.GLUE_JOB} : {etat['JobRunState']} {etat.get('ErrorMessage', '')}")
    log.info("Job terminé en %s s", etat.get("ExecutionTime"))


def lancer_crawler(glue) -> None:
    """Lance le crawler, attend la fin et affiche les tables cataloguées."""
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


def executer(bucket_input: str = config.S3_BUCKET_INPUT, role: str = config.GLUE_ROLE,
             region: str = config.AWS_REGION, lancer: bool = True) -> list[str]:
    """Crée ou met à jour base, job, crawler et workflow; lance le job puis le crawler.
    Retourne la liste des tables du catalogue."""
    glue = boto3.client("glue", region_name=region)
    role = arn_du_role(role, region)
    creer_base(glue)
    creer_job(glue, bucket_input, role)
    creer_crawler(glue, bucket_input, role)
    creer_workflow(glue)
    if lancer:
        lancer_job(glue)
        lancer_crawler(glue)
    return [t["Name"] for t in glue.get_tables(DatabaseName=config.GLUE_DATABASE)["TableList"]]


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket-input", default=config.S3_BUCKET_INPUT)
    p.add_argument("--role", default=config.GLUE_ROLE, help="nom ou ARN du rôle IAM")
    p.add_argument("--region", default=config.AWS_REGION)
    p.add_argument("--lancer", action="store_true", help="lance le job, puis le crawler")
    args = p.parse_args()

    executer(args.bucket_input, args.role, args.region, args.lancer)


if __name__ == "__main__":
    main()
