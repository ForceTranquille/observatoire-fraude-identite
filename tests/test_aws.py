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
    assert len(requetes) == 9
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


@mock_aws
def test_copies_brutes_rangees_par_source(tmp_path):
    for nom in ("cafc-open-gouv-database.csv", "autre_extraction.csv", "hibp_breaches.json", "cafc_index_az.html",
                "notes.txt"):
        (tmp_path / nom).write_text("x", encoding="utf-8")
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="entree")
    assert envoyer_s3.envoyer_brut(s3, "entree", tmp_path) == 3
    cles = {o["Key"] for o in s3.list_objects_v2(Bucket="entree")["Contents"]}
    assert cles == {"raw/cafc/cafc-open-gouv-database.csv", "raw/fuites/hibp_breaches.json",
                    "raw/pages/cafc_index_az.html"}
    assert envoyer_s3.envoyer_script_glue(s3, "entree") == "s3://entree/scripts/glue_job_etl.py"


@mock_aws
def test_lecture_du_csv_de_resultats_athena():
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=config.S3_BUCKET_OUTPUT)
    s3.put_object(Bucket=config.S3_BUCKET_OUTPUT, Key="athena/abc-123.csv",
                  Body='"province","atteintes_identite"\n"Ontario","43354"\n"Québec","42543"\n'.encode())
    df = athena_executer.lire_resultat(s3, f"s3://{config.S3_BUCKET_OUTPUT}/athena/abc-123.csv")
    assert list(df.columns) == ["province", "atteintes_identite"]
    assert df.loc[df.province == "Québec", "atteintes_identite"].item() == 42543
    assert athena_executer.nom_fichier(2, "Provinces les plus touchées") == "02_provinces_les_plus_touchees.csv"


@mock_aws
def test_job_glue_et_workflow():
    import glue_catalogue

    glue = boto3.client("glue", region_name="us-east-1")
    glue_catalogue.creer_base(glue)
    glue_catalogue.creer_job(glue, "entree", "arn:aws:iam::123456789012:role/CapstoneGlueRole")
    glue_catalogue.creer_crawler(glue, "entree", "CapstoneGlueRole")
    glue_catalogue.creer_workflow(glue)
    job = glue.get_job(JobName=config.GLUE_JOB)["Job"]
    assert job["Command"]["ScriptLocation"] == "s3://entree/scripts/glue_job_etl.py"
    assert job["DefaultArguments"]["--BUCKET_INPUT"] == "entree"
    conditionnel = glue.get_trigger(Name=config.GLUE_TRIGGER_CRAWLER)["Trigger"]
    assert conditionnel["Actions"] == [{"CrawlerName": config.GLUE_CRAWLER}]


@mock_aws
def test_declencheur_existant_remis_a_jour():
    """Une ancienne version lançait le crawler depuis le déclencheur planifié : il doit maintenant lancer le job."""
    import glue_catalogue

    glue = boto3.client("glue", region_name="us-east-1")
    glue.create_workflow(Name=config.GLUE_WORKFLOW)
    glue.create_trigger(Name=config.GLUE_TRIGGER, WorkflowName=config.GLUE_WORKFLOW, Type="SCHEDULED",
                        Schedule="cron(0 12 ? * MON *)", Actions=[{"CrawlerName": config.GLUE_CRAWLER}])
    glue_catalogue.creer_workflow(glue)
    planifie = glue.get_trigger(Name=config.GLUE_TRIGGER)["Trigger"]
    assert planifie["Actions"] == [{"JobName": config.GLUE_JOB}]
