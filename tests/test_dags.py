"""Le DAG Airflow se charge sans erreur et garde la forme prévue.

Ignoré si Airflow n'est pas installé (il vit dans l'image Docker, pas dans requirements.txt).
"""

from pathlib import Path

import pytest

pytest.importorskip("airflow")

from airflow.models import DagBag  # noqa: E402
from airflow.utils.trigger_rule import TriggerRule  # noqa: E402

DOSSIER = Path(__file__).resolve().parents[1] / "orchestration" / "dags"


@pytest.fixture(scope="module")
def dag():
    sac = DagBag(dag_folder=str(DOSSIER), include_examples=False)
    assert not sac.import_errors
    return sac.get_dag("pipeline_fraude_identite")


def test_toutes_les_etapes_sont_presentes(dag):
    attendues = {"collecte", "graphiques", "sql_local", "verifier_kafka", "kafka_producer",
                 "kafka_consumer", "verifier_aws", "aws_s3", "aws_glue", "aws_athena", "rapport"}
    assert set(dag.task_ids) == attendues


def test_ordre_des_dependances(dag):
    assert dag.get_task("collecte").downstream_task_ids == {"graphiques", "sql_local", "verifier_kafka"}
    assert dag.get_task("aws_s3").upstream_task_ids == {"verifier_aws"}
    assert dag.get_task("rapport").upstream_task_ids == {"graphiques", "sql_local", "aws_athena"}


def test_chaque_lundi_sans_rattrapage(dag):
    assert dag.schedule_interval == "0 6 * * 1"
    assert dag.catchup is False


def test_le_rapport_tourne_meme_si_une_branche_est_sautee(dag):
    assert dag.get_task("rapport").trigger_rule == TriggerRule.ALL_DONE
    assert dag.get_task("verifier_aws").trigger_rule == TriggerRule.ALL_DONE
    assert dag.get_task("verifier_kafka").ignore_downstream_trigger_rules is False
