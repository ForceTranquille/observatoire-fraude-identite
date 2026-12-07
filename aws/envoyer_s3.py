"""Étape AWS 1 : déposer les données dans S3.

Structure du bucket (la même que dans le laboratoire Glue du cours) :

    s3://<bucket>/raw/        copies brutes (CSV du CAFC, JSON des fuites, HTML)
    s3://<bucket>/curated/    tables nettoyées en Parquet, partitionnées par année
    s3://<bucket>/flux/       lots JSON Lines écrits par le consommateur Kafka
    s3://<bucket>/athena/     résultats des requêtes Athena

Les identifiants AWS viennent de l'environnement (aws configure, variables
AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY ou rôle IAM). Rien n'est écrit dans
le code.

    python aws/envoyer_s3.py --bucket s3-c71-fraude-<nom> --region us-east-1
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

import boto3
import pandas as pd
from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fraude import config  # noqa: E402

log = logging.getLogger("aws.s3")

TABLES = {
    "signalements": ["annee"],
    "fuites": [],
    "police_identite": [],
    "fiches_fraudes": [],
    "nouvelles_cafc": [],
}


def creer_bucket(s3, bucket: str, region: str) -> None:
    try:
        s3.head_bucket(Bucket=bucket)
        log.info("Bucket existant : %s", bucket)
        return
    except ClientError:
        pass
    options = {} if region == "us-east-1" else {"CreateBucketConfiguration": {"LocationConstraint": region}}
    s3.create_bucket(Bucket=bucket, **options)
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
        "BlockPublicAcls": True, "IgnorePublicAcls": True,
        "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    log.info("Bucket créé (privé, versionné) : %s", bucket)


def envoyer_dossier(s3, local: Path, bucket: str, prefixe: str) -> int:
    n = 0
    for fichier in sorted(p for p in local.rglob("*") if p.is_file()):
        cle = f"{prefixe}/{fichier.relative_to(local).as_posix()}"
        s3.upload_file(str(fichier), bucket, cle)
        n += 1
    log.info("%d fichiers -> s3://%s/%s/", n, bucket, prefixe)
    return n


def envoyer_tables(s3, bucket: str) -> None:
    """Réécrit chaque table en Parquet partitionné, puis l'envoie dans curated/."""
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
                df.to_parquet(dossier, partition_cols=partitions, index=False)
            else:
                dossier.mkdir(parents=True)
                df.to_parquet(dossier / f"{table}.parquet", index=False)
            envoyer_dossier(s3, dossier, bucket, f"curated/{table}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--bucket", required=True)
    p.add_argument("--region", default="us-east-1")
    p.add_argument("--sans-brut", action="store_true", help="ne pas envoyer data/brut (75 Mo)")
    args = p.parse_args()

    s3 = boto3.client("s3", region_name=args.region)
    creer_bucket(s3, args.bucket, args.region)
    if not args.sans_brut and config.BRUT.exists():
        envoyer_dossier(s3, config.BRUT, args.bucket, "raw")
    envoyer_tables(s3, args.bucket)
    flux = config.DONNEES / "flux"
    if flux.exists():
        envoyer_dossier(s3, flux, args.bucket, "flux")


if __name__ == "__main__":
    main()
