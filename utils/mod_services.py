"""Vérifie si Kafka et AWS sont joignables avant que mod_main.py les utilise.

mod_main.py lance toute la chaîne. Kafka (Docker) et AWS (lab du cours) ne sont pas
toujours démarrés : on teste d'abord, et l'étape est sautée avec un avertissement
clair au lieu de planter après une longue attente.
"""

from __future__ import annotations

import importlib
import socket

from utils import mod_config as config

# Délais courts pour la vérification : sans eux, un port qui ne parle pas Kafka
# bloquerait 30 secondes (délai d'amorçage par défaut de kafka-python 3).
PARAMS_SONDE = {"request_timeout_ms": 8000, "bootstrap_timeout_ms": 5000}


def port_ouvert(serveur: str, delai: float = 1.5) -> bool:
    """Vrai si quelque chose écoute sur hôte:port."""
    hote, _, port = serveur.partition(":")
    try:
        with socket.create_connection((hote, int(port or 9092)), timeout=delai):
            return True
    except OSError:
        return False


def kafka_disponible(serveur: str = config.KAFKA_BOOTSTRAP, delai: float = 1.5) -> bool:
    """Vrai si un broker Kafka répond vraiment (docker compose up -d kafka).

    Un port ouvert ne suffit pas : Docker Desktop accepte la connexion même
    quand Kafka n'a pas fini de démarrer. On demande donc la liste des topics.
    """
    if not port_ouvert(serveur, delai):
        return False
    try:
        from kafka import KafkaConsumer
        from kafka.errors import KafkaError
    except ImportError:
        return False
    try:
        client = KafkaConsumer(bootstrap_servers=serveur, **PARAMS_SONDE)
    except (KafkaError, OSError, ValueError):
        return False
    try:
        client.topics()
        return True
    except (KafkaError, OSError, ValueError):
        return False
    finally:
        client.close()


def aws_identite(region: str = config.AWS_REGION) -> tuple[str | None, str]:
    """Retourne (ARN, message). ARN vaut None si aucun identifiant valide n'est trouvé."""
    try:
        import boto3
        from botocore.config import Config
        from botocore.exceptions import BotoCoreError, ClientError
    except ImportError:
        return None, "boto3 n'est pas installé"
    session = boto3.Session()
    if session.get_credentials() is None:
        return None, "aucun identifiant AWS (fichier ~/.aws/credentials absent)"
    try:
        sts = session.client("sts", region_name=region,
                             config=Config(connect_timeout=5, read_timeout=5, retries={"max_attempts": 1}))
        return sts.get_caller_identity()["Arn"], "ok"
    except ClientError as erreur:
        code = erreur.response.get("Error", {}).get("Code", "")
        if "Expired" in code or "InvalidClientTokenId" in code:
            return None, "identifiants expirés : refaire Start Lab et recopier le bloc AWS CLI"
        return None, f"AWS a refusé la connexion ({code})"
    except BotoCoreError as erreur:
        return None, f"AWS injoignable ({erreur.__class__.__name__})"


def module_aws(nom: str):
    """Importe un module du dossier aws/ (mod_s3, mod_glue, mod_athena)."""
    return importlib.import_module(f"aws.{nom}")
