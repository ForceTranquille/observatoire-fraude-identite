"""Consommateur Kafka : abonné aux topics du producteur.

Pour chaque message :
- il valide le signalement (objet Signalement; un message incomplet est rejeté
  et journalisé au lieu de faire tomber le consommateur);
- il tient des compteurs par province et par catégorie;
- il publie une alerte dans fraude.alertes quand le signalement est une
  atteinte à l'identité;
- il écrit les messages en lots JSON Lines dans data/flux/, partitionnés par
  date, prêts à être envoyés dans S3.

    python -m fraude.streaming.consumer --max-messages 5000
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone

from kafka import KafkaConsumer, KafkaProducer

from fraude import config
from fraude.modeles import Signalement

log = logging.getLogger("fraude.consumer")

SORTIE = config.DONNEES / "flux"


def _ecrire_lot(lignes: list[dict], prefixe: str) -> None:
    if not lignes:
        return
    maintenant = datetime.now(timezone.utc)
    dossier = SORTIE / prefixe / f"annee={maintenant:%Y}" / f"mois={maintenant:%m}" / f"jour={maintenant:%d}"
    dossier.mkdir(parents=True, exist_ok=True)
    with open(dossier / f"lot_{maintenant:%H%M%S%f}.jsonl", "w", encoding="utf-8") as f:
        for ligne in lignes:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")


class Traitement:
    """Ce que le consommateur fait de chaque signalement reçu."""

    def __init__(self, alertes: KafkaProducer | None):
        self.alertes = alertes
        self.stats = Counter()
        self.par_province = Counter()
        self.par_categorie = Counter()
        self.lot: list[dict] = []

    def recevoir(self, message: dict) -> None:
        """Valide un message, met à jour les compteurs et publie une alerte si l'identité est touchée."""
        try:
            s = Signalement.depuis_message(message)
        except (KeyError, TypeError, ValueError) as erreur:
            self.stats["rejetes"] += 1
            log.warning("Message rejeté (%s) : %s", erreur, str(message)[:200])
            return
        self.stats["signalements"] += 1
        self.par_province[s.province] += 1
        self.par_categorie[s.categorie] += 1
        if s.est_victime:
            self.stats["victimes"] += 1
        if s.a_perdu_de_l_argent:
            self.stats["avec_perte"] += 1
        if s.atteinte_identite:
            self.stats["alertes_identite"] += 1
            if self.alertes is not None:
                self.alertes.send(config.TOPIC_ALERTES, value={
                    "identifiant": s.identifiant, "date_recue": s.date_recue.isoformat(),
                    "province": s.province, "categorie": s.categorie, "tranche_age": s.tranche_age,
                })
        self.lot.append(asdict(s))

    def vider(self) -> None:
        """Écrit le lot courant en JSONL dans data/flux et le vide."""
        _ecrire_lot(self.lot, "signalements")
        self.lot = []

    def bilan(self, duree: float) -> dict:
        """Statistiques du traitement : volumes, alertes, débit, provinces et catégories en tête."""
        return {
            **self.stats,
            "duree_s": round(duree, 1),
            "debit_msg_s": round(self.stats["signalements"] / duree, 1) if duree else None,
            "top_provinces": dict(self.par_province.most_common(5)),
            "top_categories": dict(self.par_categorie.most_common(5)),
        }


def ignorer_arriere(serveur: str = config.KAFKA_BOOTSTRAP, attente_s: int = 15) -> None:
    """Place le groupe à la fin des topics avant une nouvelle publication.

    Sans ça, un consumer du groupe « observatoire-fraude » commencerait par les
    messages laissés par une exécution précédente, et le bilan de main.py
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
                _ecrire_lot([message.value], "fuites")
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
