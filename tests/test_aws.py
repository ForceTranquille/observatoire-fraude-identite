import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from fraude import config, nettoyage
from fraude.collecte import fichier_cafc

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aws"))
import athena_executer  # noqa: E402
import envoyer_s3  # noqa: E402


def test_decoupage_des_requetes_athena():
    requetes = athena_executer.requetes(athena_executer.FICHIER_SQL.read_text(encoding="utf-8"))
    assert len(requetes) == 8
    for titre, sql in requetes:
        assert titre and sql.lstrip().upper().startswith("SELECT")
        assert "c71_glue_db." in sql and not sql.rstrip().endswith(";")


@pytest.fixture
def tables_echantillon(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TRAITE", tmp_path)
    df = nettoyage.nettoyer(fichier_cafc.lire(config.ECHANTILLON / "cafc_echantillon.csv"))
    df.to_parquet(tmp_path / "signalements.parquet", index=False)
    return df


@mock_aws
def test_envoi_s3_sans_doublons(tables_echantillon, monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    s3 = boto3.client("s3", region_name="us-east-1")
    envoyer_s3.creer_bucket(s3, config.S3_BUCKET_INPUT, "us-east-1", tls_obligatoire=False)
    envoyer_s3.envoyer_tables(s3, config.S3_BUCKET_INPUT)
    premier = {o["Key"] for o in s3.list_objects_v2(Bucket=config.S3_BUCKET_INPUT)["Contents"]}
    envoyer_s3.envoyer_tables(s3, config.S3_BUCKET_INPUT)  # deuxième envoi
    second = {o["Key"] for o in s3.list_objects_v2(Bucket=config.S3_BUCKET_INPUT)["Contents"]}
    assert premier == second
    assert any(k.startswith("curated/signalements/annee=2021/") for k in second)
    # Le bucket est privé
    blocage = s3.get_public_access_block(Bucket=config.S3_BUCKET_INPUT)["PublicAccessBlockConfiguration"]
    assert all(blocage.values())
