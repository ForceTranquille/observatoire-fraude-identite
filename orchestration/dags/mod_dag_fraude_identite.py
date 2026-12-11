"""DAG Airflow du pipeline sur la fraude et le vol d'identité.

mod_main.py enchaîne tout dans un seul processus. Ici, chacune des dix étapes devient une
tâche Airflow : l'ordre est déclaré une fois (le graphe orienté acyclique), chaque tâche a son
journal, ses reprises et son état dans l'interface web, et le tout peut se lancer chaque lundi
sans intervention.

    debut ─ collecte ─┬─ graphiques ──────────────────────────────────────────┐
                      ├─ sql_local ───────────────────────────────────────────┤
                      ├─ bases_donnees (PostgreSQL, MongoDB) ─────────────────┤
                      ├─ eda (T2) ─ pretraitement (T3) ─ modele (T4) ─────────┤
                      └─ verifier_kafka ─ kafka_producer ─ kafka_consumer ─┐  │
                                                                           ▼  │
                            verifier_aws ─ s3 ─ glue ─ athena ────────────────┴─ rapport ─ fin

Les deux bouts, debut et fin, sont des BashOperator, comme les tâches 1 et 3 du travail
Airflow du cours : une commande shell qui écrit dans le journal où en est la chaîne.

Kafka et AWS sont facultatifs, comme dans mod_main.py : si le broker ou les identifiants AWS
sont absents, les tâches qui en dépendent sont sautées (état « skipped ») et le rapport est
quand même produit. Les modules du projet sont importés dans les fonctions des tâches, pas
en haut du fichier : Airflow relit ce fichier toutes les 30 secondes, et la lecture doit
rester instantanée.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow import DAG
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator, ShortCircuitOperator
from airflow.utils.trigger_rule import TriggerRule

# Racine du projet : /opt/airflow/projet dans le conteneur (volume Docker), ou le dépôt en local.
RACINE = Path(os.environ.get("PROJET_RACINE", Path(__file__).resolve().parents[2]))
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

# Dans Docker, Kafka s'appelle « kafka:29092 »; depuis la machine, 127.0.0.1:9092.
SERVEUR_KAFKA = os.environ.get("KAFKA_BOOTSTRAP", "127.0.0.1:9092")


# ----------------------------------------------------------------------------------------
# Fonctions des tâches. Une valeur retournée est enregistrée dans XCom, la petite boîte aux
# lettres d'Airflow : on y met des compteurs, jamais des DataFrames.
# ----------------------------------------------------------------------------------------

def collecter(params, **_):
    """Étape 1 : fichier du Centre antifraude, API Statistique Canada, API fuites, scraping, JSON."""
    from utils import mod_pipeline
    bilan = mod_pipeline.executer(echantillon=bool(params["echantillon"]))
    if bilan["sources_manquantes"]:
        # Une source qui flanche est souvent un problème réseau passager : l'échec
        # déclenche les reprises prévues plus bas (retries) avant d'abandonner.
        raise RuntimeError(f"Sources manquantes : {', '.join(bilan['sources_manquantes'])}")
    return bilan


def faire_graphiques(**_):
    """Étape 2 : les cinq graphiques de docs/figures/."""
    from utils import mod_visualisation
    mod_visualisation.main()


def faire_sql_local(**_):
    """Étape 3 : les requêtes SQL dans SQLite (sans compte AWS)."""
    from io_d import mod_bd
    resultats = mod_bd.main(afficher=False)
    return {nom: len(resultat) for nom, resultat in resultats.items()}


def collecter_bases(params, ti, **_):
    """Étape 4 : PostgreSQL (transactions par carte) et MongoDB (fuites en documents).

    Une base qui ne tourne pas est sautée avec un avertissement dans le journal; une base qui
    tourne mais échoue fait échouer la tâche.
    """
    from utils import mod_bases
    if params["sans_bases"]:
        print("PostgreSQL et MongoDB sautés (paramètre sans_bases)")
        return {}
    collecte = ti.xcom_pull(task_ids="collecte") or {}
    resultat = mod_bases.executer(echantillon=bool(params["echantillon"]),
                                  fuites_collectees=bool(collecte.get("fuites")))
    for base, message in resultat["avertissements"]:
        print(f"{base} : {message}")
    if resultat["erreurs"]:
        raise RuntimeError("; ".join(f"{base} : {message}" for base, message in resultat["erreurs"]))
    return {cle: resultat[cle] for cle in ("postgres", "mongo") if resultat[cle]}


def faire_eda(**_):
    """T2 : assemble les sources en une table et l'explore (rapports/eda.md)."""
    from utils import mod_pretraitement
    return mod_pretraitement.etape_eda()


def faire_pretraitement(**_):
    """T3 : prétraitement, puis le fournisseur livre X1..XN, y en CSV et JSON, découpé 80/20."""
    from utils import mod_pretraitement
    return mod_pretraitement.etape_pretraitement()


def developper_modele(params, **_):
    """T4 : développe le modèle f sur les 80 % et l'évalue sur les 20 % (rapports/modele.md)."""
    if params["sans_modele"]:
        print("Modèle non développé (paramètre sans_modele)")
        return None
    from utils import mod_modele
    resultat = mod_modele.etape_modele()
    return {"meilleur": resultat["meilleur"], **resultat["resultats"][resultat["meilleur"]]}


def kafka_est_disponible(params, **_):
    """Vrai si on veut Kafka et que le broker répond (docker compose up -d kafka)."""
    if params["sans_kafka"]:
        return False
    from utils import mod_services
    return mod_services.kafka_disponible(SERVEUR_KAFKA)


def publier_kafka(params, **_):
    """Étape 5a : le producer publie les signalements dans le topic."""
    from streaming import consumer, producer
    consumer.ignorer_arriere(SERVEUR_KAFKA)
    return producer.executer(serveur=SERVEUR_KAFKA, limite=int(params["messages_kafka"]),
                             avec_fuite=not params["echantillon"])


def consommer_kafka(ti, **_):
    """Étape 5b : le consumer lit les topics, compte, publie les alertes et écrit les lots JSON."""
    from streaming import consumer
    publies = ti.xcom_pull(task_ids="kafka_producer")["publies"]
    return consumer.executer(serveur=SERVEUR_KAFKA, max_messages=publies, attente_max=30)


def aws_est_disponible(params, **_):
    """Vrai si on veut AWS et que des identifiants valides sont présents."""
    if params["sans_aws"]:
        return False
    from utils import mod_services
    arn, raison = mod_services.aws_identite()
    if arn is None:
        print(f"AWS non disponible : {raison}")
    return arn is not None


def envoyer_s3(params, **_):
    """Étape 6 : buckets d'entrée et de sortie, puis dépôt des fichiers."""
    from utils import mod_services
    return mod_services.module_aws("mod_s3").executer(sans_brut=bool(params["echantillon"]))


def lancer_glue(params, **_):
    """Étape 7 : base, job ETL, crawler et workflow Glue."""
    from utils import mod_services
    tables = mod_services.module_aws("mod_glue").executer(lancer=not params["sans_job_glue"])
    return {"tables_glue": len(tables)}


def lancer_athena(**_):
    """Étape 8 : les neuf requêtes Athena; chaque résultat est relu et copié dans rapports/athena/."""
    from utils import mod_services
    resultats = mod_services.module_aws("mod_athena").executer_tout()
    reussies = sum(resultat is not None for _titre, resultat in resultats)
    if reussies < len(resultats):
        raise RuntimeError(f"{len(resultats) - reussies} requête(s) Athena en échec")
    return {"requetes": len(resultats), "requetes_ok": reussies}


def faire_rapport(ti, **_):
    """Étape 9 : rapports/report.md, avec le bilan de ce qui a vraiment tourné."""
    from io_d import mod_rapport
    bilan = ti.xcom_pull(task_ids="collecte")
    if bilan is None:
        raise RuntimeError("Pas de bilan de collecte : le rapport ne peut pas être produit")
    # Comme mod_main.py, on produit le rapport même si une étape AWS a échoué, en le signalant.
    etats = {t.task_id: t.state for t in ti.get_dagrun().get_task_instances()}
    echecs_aws = [nom for nom in ("aws_s3", "aws_glue", "aws_athena")
                  if etats.get(nom) in ("failed", "upstream_failed")]
    bilan.update(ti.xcom_pull(task_ids="bases_donnees") or {})
    jeu, modele = ti.xcom_pull(task_ids="pretraitement"), ti.xcom_pull(task_ids="modele")
    if jeu:
        bilan["jeu_tabulaire"] = jeu
    if modele:
        bilan["modele"] = modele
    publies, lus = ti.xcom_pull(task_ids="kafka_producer"), ti.xcom_pull(task_ids="kafka_consumer")
    if publies and lus:
        bilan["kafka"] = {**lus, "publies": publies["publies"]}
    glue, athena = ti.xcom_pull(task_ids="aws_glue"), ti.xcom_pull(task_ids="aws_athena")
    if glue or athena or echecs_aws:
        bilan["aws"] = {**(glue or {}), **({"requetes_ok": athena["requetes_ok"]} if athena else {}),
                        "erreurs": echecs_aws}
    mod_rapport.main(afficher=False, execution=bilan)


# ----------------------------------------------------------------------------------------
# Le DAG
# ----------------------------------------------------------------------------------------

arguments = {
    "owner": "rabi",
    "retries": 2,                          # une source HTTP peut flancher : on réessaie
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    dag_id="pipeline_fraude_identite",
    description="Observatoire de la fraude et du vol d'identité : collecte, Kafka, AWS, rapport",
    default_args=arguments,
    # Chaque lundi à 6 h (heure de Montréal), comme le workflow Glue et la chaîne CML.
    schedule="0 6 * * 1",
    start_date=pendulum.datetime(2026, 12, 7, tz="America/Toronto"),
    catchup=False,
    max_active_runs=1,
    tags=["420-C71-BB", "fraude-identite"],
    params={
        "echantillon": Param(False, type="boolean", description="Démo : les 3 000 signalements du dépôt"),
        "sans_bases": Param(False, type="boolean", description="Sauter PostgreSQL et MongoDB"),
        "sans_kafka": Param(False, type="boolean", description="Sauter l'étape Kafka"),
        "sans_modele": Param(False, type="boolean", description="Préparer X1..XN, y sans développer le modèle"),
        "sans_aws": Param(False, type="boolean", description="Sauter S3, Glue et Athena"),
        "sans_job_glue": Param(False, type="boolean", description="Ne pas relancer le job Glue ni le crawler"),
        "messages_kafka": Param(5000, type="integer", minimum=100, description="Signalements rejoués dans Kafka"),
    },
    doc_md=__doc__,
) as dag:

    # {{ ds }} est un gabarit Jinja qu'Airflow remplace par la date logique du run.
    debut = BashOperator(task_id="debut", retries=0,
                         bash_command='echo "Démarrage de la collecte de données ({{ ds }})"')
    collecte = PythonOperator(task_id="collecte", python_callable=collecter)
    graphiques = PythonOperator(task_id="graphiques", python_callable=faire_graphiques)
    sql_local = PythonOperator(task_id="sql_local", python_callable=faire_sql_local)
    # Rejouable sans risque : la table PostgreSQL est rechargée seulement si le fichier change,
    # et la collection MongoDB est remplacée en entier.
    bases_donnees = PythonOperator(task_id="bases_donnees", python_callable=collecter_bases, retries=1)
    # Le pipeline du cours : T1 collecte >> T2 EDA >> T3 prétraitement >> T4 développement du modèle.
    eda = PythonOperator(task_id="eda", python_callable=faire_eda)
    pretraitement = PythonOperator(task_id="pretraitement", python_callable=faire_pretraitement)
    modele = PythonOperator(task_id="modele", python_callable=developper_modele, retries=0,
                            execution_timeout=timedelta(minutes=30))

    # ignore_downstream_trigger_rules=False : seule la branche concernée est sautée,
    # le rapport (règle all_done) tourne quand même.
    verifier_kafka = ShortCircuitOperator(task_id="verifier_kafka", python_callable=kafka_est_disponible,
                                          ignore_downstream_trigger_rules=False)
    # Pas de reprise : le producer republierait tout le topic (doublons) et le consumer ne relirait
    # pas les messages déjà validés (lots JSON partiels). On relance plutôt le run complet.
    kafka_producer = PythonOperator(task_id="kafka_producer", python_callable=publier_kafka, retries=0)
    kafka_consumer = PythonOperator(task_id="kafka_consumer", python_callable=consommer_kafka, retries=0)

    verifier_aws = ShortCircuitOperator(task_id="verifier_aws", python_callable=aws_est_disponible,
                                        ignore_downstream_trigger_rules=False,
                                        trigger_rule=TriggerRule.ALL_DONE)
    aws_s3 = PythonOperator(task_id="aws_s3", python_callable=envoyer_s3)
    aws_glue = PythonOperator(task_id="aws_glue", python_callable=lancer_glue,
                              execution_timeout=timedelta(minutes=20),
                              retries=0)   # une reprise risque de chevaucher le job Glue encore en cours
    aws_athena = PythonOperator(task_id="aws_athena", python_callable=lancer_athena)

    rapport = PythonOperator(task_id="rapport", python_callable=faire_rapport,
                             trigger_rule=TriggerRule.ALL_DONE)
    # fin ferme le run. Elle attend le rapport, mais aussi les dernières tâches de chaque branche :
    # avec none_failed, une branche sautée (Kafka ou AWS absent) ne la bloque pas, alors qu'une
    # étape en échec la met en « upstream_failed », et le run entier passe en échec dans l'interface.
    fin = BashOperator(task_id="fin", retries=0, bash_command='echo "Fin du traitement"',
                       trigger_rule=TriggerRule.NONE_FAILED)

    debut >> collecte >> [graphiques, sql_local, bases_donnees, eda, verifier_kafka]
    eda >> pretraitement >> modele
    pretraitement >> verifier_aws   # S3 reçoit aussi le jeu tabulaire
    verifier_kafka >> kafka_producer >> kafka_consumer >> verifier_aws
    verifier_aws >> aws_s3 >> aws_glue >> aws_athena
    [graphiques, sql_local, bases_donnees, modele, aws_athena] >> rapport >> fin
    [collecte, bases_donnees, modele, kafka_consumer, aws_athena] >> fin
