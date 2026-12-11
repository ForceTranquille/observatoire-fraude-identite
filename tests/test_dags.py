"""Les DAG Airflow se chargent sans erreur et gardent la forme prévue.

Ignoré si Airflow n'est pas installé (il vit dans l'image Docker, pas dans requirements.txt).
"""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

from airflow.models import DagBag  # noqa: E402
from airflow.utils.trigger_rule import TriggerRule  # noqa: E402

DOSSIER = Path(__file__).resolve().parents[1] / "orchestration" / "dags"


@pytest.fixture(scope="module")
def sac():
    sac = DagBag(dag_folder=str(DOSSIER), include_examples=False)
    assert not sac.import_errors
    return sac


@pytest.fixture(scope="module")
def dag(sac):
    return sac.get_dag("pipeline_fraude_identite")


def test_toutes_les_etapes_sont_presentes(dag):
    attendues = {"debut", "collecte", "graphiques", "sql_local", "bases_donnees", "eda", "pretraitement", "modele",
                 "verifier_kafka", "kafka_producer",
                 "kafka_consumer", "verifier_aws", "aws_s3", "aws_glue", "aws_athena", "rapport", "fin"}
    assert set(dag.task_ids) == attendues


def test_ordre_des_dependances(dag):
    assert dag.get_task("debut").downstream_task_ids == {"collecte"}
    assert dag.get_task("collecte").downstream_task_ids == {"graphiques", "sql_local", "bases_donnees", "eda",
                                                            "verifier_kafka", "fin"}
    assert dag.get_task("eda").downstream_task_ids == {"pretraitement"}
    assert dag.get_task("pretraitement").downstream_task_ids == {"modele", "verifier_aws"}
    assert dag.get_task("aws_s3").upstream_task_ids == {"verifier_aws"}
    assert dag.get_task("rapport").upstream_task_ids == {"graphiques", "sql_local", "bases_donnees", "modele",
                                                         "aws_athena"}
    assert dag.get_task("fin").upstream_task_ids == {"rapport", "collecte", "bases_donnees", "modele",
                                                     "kafka_consumer", "aws_athena"}


def test_les_bouts_sont_des_commandes_bash(dag):
    for nom in ("debut", "fin"):
        assert dag.get_task(nom).task_type == "BashOperator"
    assert "Fin du traitement" in dag.get_task("fin").bash_command


def test_chaque_lundi_sans_rattrapage(dag):
    assert dag.schedule_interval == "0 6 * * 1"
    assert dag.catchup is False


def test_le_rapport_tourne_meme_si_une_branche_est_sautee(dag):
    assert dag.get_task("rapport").trigger_rule == TriggerRule.ALL_DONE
    assert dag.get_task("verifier_aws").trigger_rule == TriggerRule.ALL_DONE
    assert dag.get_task("verifier_kafka").ignore_downstream_trigger_rules is False
    # fin passe si des branches sont sautées, mais pas si une étape a échoué.
    assert dag.get_task("fin").trigger_rule == TriggerRule.NONE_FAILED

