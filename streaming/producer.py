"""Producteur Kafka (producer).

Il publie deux flux :
- fraude.signalements : les signalements du CAFC, rejoués dans l'ordre des
  dates comme s'ils arrivaient en direct (le fichier n'est publié qu'une fois
  par trimestre, donc on simule l'arrivée);
- fraude.fuites : la dernière fuite de données du catalogue public,
  interrogée à intervalle régulier (vrai flux en direct).

    python -m streaming.producer --vitesse 200 --limite 5000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time

import pandas as pd
from kafka import KafkaProducer
from kafka.errors import KafkaError

try:  # le nom de l'exception a changé entre kafka-python 2.x et 3.x
    from kafka.errors import NoBrokersAvailable as _PasDeBroker
except ImportError:
    _PasDeBroker = KafkaError

from utils import mod_api_fuites as api_fuites
from utils import mod_config as config

log = logging.getLogger("fraude.producer")

CHAMPS = ["identifiant", "date_recue", "canal", "province", "categorie", "methode", "genre",
          "langue", "tranche_age", "type_plainte", "nb_victimes", "perte"]


def connecter(serveur: str, essais: int = 30) -> KafkaProducer:
    """Kafka prend quelques secondes à démarrer dans Docker : on réessaie."""
    for essai in range(1, essais + 1):
        try:
            return KafkaProducer(
                bootstrap_servers=serveur,
                key_serializer=lambda k: str(k).encode(),
                value_serializer=lambda v: json.dumps(v, ensure_ascii=False, default=str).encode(),
                acks="all", linger_ms=20,
            )
        except (_PasDeBroker, KafkaError):
            log.info("Kafka pas encore prêt (%d/%d)", essai, essais)
            time.sleep(2)
    raise RuntimeError(f"Impossible de joindre Kafka sur {serveur}")


def charger_signalements() -> pd.DataFrame:
    """Lit les signalements nettoyés (ou l'échantillon) à rejouer dans Kafka."""
    chemin = config.TRAITE / "signalements.parquet"
    if chemin.exists():
        return pd.read_parquet(chemin, columns=CHAMPS)
    # Sans collecte préalable, on rejoue l'échantillon versionné dans le dépôt.
    from io_d import mod_fichiers as fichier_cafc
    from utils import mod_transformations as nettoyage
    brut = fichier_cafc.lire(config.ECHANTILLON / "cafc_echantillon.csv")
    return nettoyage.nettoyer(brut)[CHAMPS]


def publier_signalements(producer: KafkaProducer, vitesse: float, limite: int | None) -> int:
    """Publie les signalements un par un dans fraude.signalements, avec la province comme clé de partition."""
    df = charger_signalements().sort_values("date_recue")
    if limite:
        df = df.tail(limite)
    pause = 1.0 / vitesse if vitesse > 0 else 0
    for n, ligne in enumerate(df.itertuples(index=False), start=1):
        message = ligne._asdict()
        producer.send(config.TOPIC_SIGNALEMENTS, key=message["province"], value=message)
        if n % 1000 == 0:
            log.info("%d signalements publiés", n)
        if pause:
            time.sleep(pause)
    producer.flush()
    return len(df)


def publier_derniere_fuite(producer: KafkaProducer) -> None:
    """Publie la fuite la plus récente du catalogue dans fraude.fuites."""
    try:
        fuite = api_fuites.derniere_fuite()
    except Exception as erreur:  # noqa: BLE001
        log.warning("Catalogue des fuites injoignable : %s", erreur)
        return
    producer.send(config.TOPIC_FUITES, key=fuite.nom, value={
        "nom": fuite.nom, "date_fuite": fuite.date_fuite, "date_ajout": fuite.date_ajout,
        "comptes_exposes": fuite.comptes_exposes, "types_donnees": list(fuite.types_donnees),
        "expose_identite": fuite.expose_identite,
    })
    producer.flush()
    log.info("Fuite publiée : %s (%d comptes)", fuite.nom, fuite.comptes_exposes)


def executer(serveur: str = config.KAFKA_BOOTSTRAP, vitesse: float = 0, limite: int | None = None,
             avec_fuite: bool = True) -> dict:
    """Publie la dernière fuite et les signalements; retourne ce qui a été publié."""
    producer = connecter(serveur)
    try:
        if avec_fuite:
            publier_derniere_fuite(producer)
        total = publier_signalements(producer, vitesse, limite)
    finally:
        producer.close()
    log.info("Terminé : %d signalements publiés sur %s", total, config.TOPIC_SIGNALEMENTS)
    return {"publies": total, "topic": config.TOPIC_SIGNALEMENTS}


def main() -> None:
    """Point d'entrée en ligne de commande (docker compose run producer)."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--serveur", default=os.getenv("KAFKA_BOOTSTRAP", config.KAFKA_BOOTSTRAP))
    p.add_argument("--vitesse", type=float, default=100, help="messages par seconde (0 = sans pause)")
    p.add_argument("--limite", type=int, default=None, help="nombre de signalements à rejouer")
    p.add_argument("--sans-fuites", action="store_true", help="ne pas interroger le catalogue des fuites")
    args = p.parse_args()

    executer(args.serveur, args.vitesse, args.limite, avec_fuite=not args.sans_fuites)


if __name__ == "__main__":
    main()
