"""Vérifie si Kafka et AWS sont joignables avant que main.py les utilise.

main.py lance toute la chaîne. Kafka (Docker) et AWS (lab du cours) ne sont pas
toujours démarrés : on teste d'abord, et l'étape est sautée avec un avertissement
clair au lieu de planter après une longue attente.
"""

from __future__ import annotations

import importlib
import socket
import sys

from fraude import config

DOSSIER_AWS = config.RACINE / "aws"


def kafka_disponible(serveur: str = config.KAFKA_BOOTSTRAP, delai: float = 1.5) -> bool:
    """Vrai si un broker répond sur hôte:port (docker compose up -d kafka)."""
    hote, _, port = serveur.partition(":")
    try:
        with socket.create_connection((hote, int(port or 9092)), timeout=delai):
            return True
    except OSError:
        return False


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
    """Importe un script du dossier aws/ (envoyer_s3, glue_catalogue, athena_executer)."""
    if str(DOSSIER_AWS) not in sys.path:
        sys.path.insert(0, str(DOSSIER_AWS))
    return importlib.import_module(nom)
