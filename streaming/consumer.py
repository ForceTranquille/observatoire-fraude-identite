"""Consommateur Kafka : abonné aux topics du producteur.

Pour chaque message :
- il valide le signalement (objet Signalement; un message incomplet est rejeté
  et journalisé au lieu de faire tomber le consommateur);
- il tient des compteurs par province et par catégorie;
- il publie une alerte dans fraude.alertes quand le signalement est une
  atteinte à l'identité;
- il écrit les messages en lots JSON Lines dans donnees/flux/, partitionnés par
  date, prêts à être envoyés dans S3.

La classe Traitement est dans modele/mod_classes.py.

    python -m streaming.consumer --max-messages 5000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time

from kafka import KafkaConsumer, KafkaProducer

from io_d.mod_fichiers import ecrire_lot
from modele.mod_classes import Traitement
from utils import mod_config as config

log = logging.getLogger("fraude.consumer")


def ignorer_arriere(serveur: str = config.KAFKA_BOOTSTRAP, attente_s: int = 15) -> None:
    """Place le groupe à la fin des topics avant une nouvelle publication.

    Sans ça, un consumer du groupe « observatoire-fraude » commencerait par les
    messages laissés par une exécution précédente, et le bilan de mod_main.py
    mélangerait anciens et nouveaux messages.
    """
    consommateur = KafkaConsumer(bootstrap_servers=serveur, group_id="observatoire-fraude",
                                 enable_auto_commit=False)
    try:
        topics = [t for t in (config.TOPIC_SIGNALEMENTS, config.TOPIC_FUITES) if t in consommateur.topics()]
        if not topics:
            return  # premier lancement : rien à ignorer
        consommateur.subscribe(topics)
        fin = time.monotonic() + attente_s
        while not consommateur.assignment() and time.monotonic() < fin:
            consommateur.poll(timeout_ms=500)
        if consommateur.assignment():
            consommateur.seek_to_end()
            for partition in consommateur.assignment():
                consommateur.position(partition)
            consommateur.commit()
    finally:
        consommateur.close()


def executer(serveur: str = config.KAFKA_BOOTSTRAP, max_messages: int | None = None, attente_max: int = 60,
             taille_lot: int = 500) -> dict:
    """S'abonne aux topics, traite les messages et retourne le bilan (aussi écrit dans rapports/)."""
    consommateur = KafkaConsumer(
        config.TOPIC_SIGNALEMENTS, config.TOPIC_FUITES,
        bootstrap_servers=serveur, group_id="observatoire-fraude",
        auto_offset_reset="earliest", enable_auto_commit=True,
        value_deserializer=lambda v: json.loads(v.decode()),
        consumer_timeout_ms=attente_max * 1000,
    )
    alertes = KafkaProducer(bootstrap_servers=serveur,
                            value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode())
    traitement = Traitement(alertes)
    debut = time.monotonic()
    try:
        for message in consommateur:
            if message.topic == config.TOPIC_FUITES:
                log.info("Nouvelle fuite reçue : %s (identité exposée : %s)",
                         message.value.get("nom"), message.value.get("expose_identite"))
                ecrire_lot([message.value], "fuites")
                continue
            traitement.recevoir(message.value)
            if len(traitement.lot) >= taille_lot:
                traitement.vider()
            recus = traitement.stats["signalements"] + traitement.stats["rejetes"]
            if max_messages and recus >= max_messages:
                break
    finally:
        traitement.vider()
        alertes.flush()
        alertes.close()
        consommateur.close()

    bilan = traitement.bilan(time.monotonic() - debut)
    config.RAPPORTS.mkdir(exist_ok=True)
    (config.RAPPORTS / "bilan_streaming.json").write_text(
        json.dumps(bilan, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Bilan : %s", bilan)
    return bilan


def main() -> None:
    """Point d'entrée en ligne de commande (docker compose run consumer)."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--serveur", default=os.getenv("KAFKA_BOOTSTRAP", config.KAFKA_BOOTSTRAP))
    p.add_argument("--taille-lot", type=int, default=500)
    p.add_argument("--max-messages", type=int, default=None, help="s'arrête après N signalements")
    p.add_argument("--attente-max", type=int, default=60, help="secondes sans message avant d'arrêter")
    args = p.parse_args()
    executer(args.serveur, args.max_messages, args.attente_max, args.taille_lot)


if __name__ == "__main__":
    main()
