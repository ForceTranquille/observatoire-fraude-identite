"""Étape AWS 1 : déposer les données dans S3.

Deux buckets, comme au cours (S3_C71_input / S3_C71_output) :

    s3://observatoire-fraude-identite-input/
        raw/        copies brutes : raw/cafc/ (CSV), raw/fuites/ (JSON), raw/pages/ (HTML)
        scripts/    script du job Glue (glue_job_etl.py)
        curated/    tables nettoyées en Parquet (signalements partitionnés par année)
        flux/       lots JSON Lines écrits par le consumer Kafka
    s3://observatoire-fraude-identite-output/
        athena/     résultats des requêtes Athena

Les identifiants AWS viennent de l'environnement (aws configure, variables
AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY ou rôle IAM). Rien n'est écrit
dans le code. Les buckets sont créés privés, versionnés et refusent les
connexions sans TLS.

    python aws/mod_s3.py
    python aws/mod_s3.py --bucket-input mon-autre-nom-input --sans-brut
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path

import boto3
import pandas as pd
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # racine du projet
from utils import mod_config as config  # noqa: E402

log = logging.getLogger("aws.s3")

TABLES = {
    "signalements": ["annee"],
    "fuites": [],
    "police_identite": [],
    "fiches_fraudes": [],
    "nouvelles_cafc": [],
    "jeu_tabulaire": ["annee"],   # le jeu X1..XN, y du fournisseur de données
}


def creer_bucket(s3, bucket: str, region: str, tls_obligatoire: bool = True) -> None:
    """Crée un bucket privé et versionné; impose HTTPS par une politique de bucket."""
    try:
        s3.head_bucket(Bucket=bucket)
        log.info("Bucket existant : %s", bucket)
        return
    except ClientError as erreur:
        code = erreur.response.get("Error", {}).get("Code")
        if code not in ("404", "NoSuchBucket"):
            # 403 : le nom est pris par un autre compte AWS. On s'arrête net.
            raise RuntimeError(f"Bucket {bucket} inaccessible ({code}) : choisissez un autre nom") from erreur
    options = {} if region == "us-east-1" else {"CreateBucketConfiguration": {"LocationConstraint": region}}
    s3.create_bucket(Bucket=bucket, **options)
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True,
        "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    if not tls_obligatoire:  # seulement pour les tests avec un faux S3 en HTTP
        log.info("Bucket créé (privé, versionné) : %s", bucket)
        return
    s3.put_bucket_policy(Bucket=bucket, Policy=json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Sid": "RefuserSansTLS", "Effect": "Deny", "Principal": "*", "Action": "s3:*",
            "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"],
            "Condition": {"Bool": {"aws:SecureTransport": "false"}},
        }],
    }))
    log.info("Bucket créé (privé, versionné, TLS obligatoire) : %s", bucket)


def vider_prefixe(s3, bucket: str, prefixe: str) -> None:
    """Supprime les anciens fichiers d'une table avant de la renvoyer.

    Sans ça, chaque envoi ajouterait des fichiers Parquet à côté des anciens
    et Athena compterait les lignes en double.
    """
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefixe)
    for page in pages:
        objets = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objets:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objets})


def envoyer_dossier(s3, local: Path, bucket: str, prefixe: str) -> int:
    """Envoie tous les fichiers d'un dossier sous un préfixe S3."""
    n = 0
    for fichier in sorted(p for p in local.rglob("*") if p.is_file()):
        s3.upload_file(str(fichier), bucket, f"{prefixe}/{fichier.relative_to(local).as_posix()}")
        n += 1
    log.info("%d fichiers -> s3://%s/%s/", n, bucket, prefixe)
    return n


# Rangement des copies brutes dans raw/ : un dossier par source, pour que
# le job Glue lise seulement le CSV du Centre antifraude.
RANGEMENT_BRUT = {".csv": "raw/cafc", ".json": "raw/fuites", ".html": "raw/pages"}
PREFIXE_CAFC = "cafc-open-gouv"
SCRIPT_GLUE = Path(__file__).with_name("glue_job_etl.py")


def envoyer_brut(s3, bucket: str, dossier: Path = config.BRUT) -> int:
    """Dépose les copies brutes dans raw/. Le job Glue lit tout raw/cafc/ :
    on n'y met donc que le CSV du Centre antifraude, après avoir vidé le dossier."""
    vider_prefixe(s3, bucket, "raw/cafc/")
    n = 0
    for fichier in sorted(p for p in dossier.iterdir() if p.is_file()):
        prefixe = RANGEMENT_BRUT.get(fichier.suffix.lower())
        if prefixe is None:
            continue
        if prefixe == "raw/cafc" and not fichier.name.startswith(PREFIXE_CAFC):
            log.info("CSV ignoré (pas une extraction du Centre antifraude) : %s", fichier.name)
            continue
        s3.upload_file(str(fichier), bucket, f"{prefixe}/{fichier.name}")
        n += 1
    log.info("%d copies brutes -> s3://%s/raw/", n, bucket)
    return n


def envoyer_script_glue(s3, bucket: str) -> str:
    """Dépose glue_job_etl.py dans scripts/ pour le job Glue."""
    cle = f"scripts/{SCRIPT_GLUE.name}"
    s3.upload_file(str(SCRIPT_GLUE), bucket, cle)
    log.info("Script Glue -> s3://%s/%s", bucket, cle)
    return f"s3://{bucket}/{cle}"


def envoyer_tables(s3, bucket: str) -> None:
    """Réécrit chaque table en Parquet, puis remplace sa version dans curated/."""
    with tempfile.TemporaryDirectory() as tmp:
        for table, partitions in TABLES.items():
            source = config.TRAITE / f"{table}.parquet"
            if not source.exists():
                log.warning("Table absente, ignorée : %s", table)
                continue
            df = pd.read_parquet(source)
            for col in df.columns:
                if str(df[col].dtype).startswith("datetime"):
                    df[col] = df[col].dt.strftime("%Y-%m-%d")
            dossier = Path(tmp) / table
            if partitions:
                # Noms de fichiers fixes (part-0.parquet) au lieu d'un UUID aléatoire
                df.to_parquet(dossier, partition_cols=partitions, index=False,
                              basename_template="part-{i}.parquet")
            else:
                dossier.mkdir(parents=True)
                df.to_parquet(dossier / f"{table}.parquet", index=False)
            vider_prefixe(s3, bucket, f"curated/{table}/")
            envoyer_dossier(s3, dossier, bucket, f"curated/{table}")


def executer(bucket_input: str = config.S3_BUCKET_INPUT, bucket_output: str = config.S3_BUCKET_OUTPUT,
             region: str = config.AWS_REGION, sans_brut: bool = False) -> dict:
    """Crée les deux buckets et y dépose tout; retourne le nombre de fichiers par dossier."""
    s3 = boto3.client("s3", region_name=region)
    creer_bucket(s3, bucket_input, region)
    creer_bucket(s3, bucket_output, region)
    bilan = {"bruts": 0, "tables": 0, "flux": 0, "fournisseur": 0}
    if not sans_brut and config.BRUT.exists():
        bilan["bruts"] = envoyer_brut(s3, bucket_input)
    envoyer_script_glue(s3, bucket_input)
    envoyer_tables(s3, bucket_input)
    bilan["tables"] = sum((config.TRAITE / f"{t}.parquet").exists() for t in TABLES)
    # Le fournisseur de données publie ses fichiers (CSV, JSON, 80/20) dans le bucket de sortie.
    fournisseur = config.DONNEES / "fournisseur"
    if fournisseur.exists():
        vider_prefixe(s3, bucket_output, "fournisseur/")
        bilan["fournisseur"] = envoyer_dossier(s3, fournisseur, bucket_output, "fournisseur")
    flux = config.FLUX
    if flux.exists():
        envoyer_dossier(s3, flux, bucket_input, "flux")
        bilan["flux"] = sum(1 for f in flux.rglob("*") if f.is_file())
    return bilan


def main() -> None:
    """Point d'entrée en ligne de commande."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket-input", default=config.S3_BUCKET_INPUT)
    p.add_argument("--bucket-output", default=config.S3_BUCKET_OUTPUT)
    p.add_argument("--region", default=config.AWS_REGION)
    p.add_argument("--sans-brut", action="store_true", help="ne pas envoyer donnees/raw (75 Mo)")
    args = p.parse_args()

    executer(args.bucket_input, args.bucket_output, args.region, args.sans_brut)


if __name__ == "__main__":
    main()
